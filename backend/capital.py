"""ZAR subledger. All commands run inside the shared immediate transaction."""

import csv
import json
from datetime import date, timedelta
from decimal import ROUND_CEILING, Decimal
from io import StringIO
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response
from pydantic import Field

from backend import sales, studio
from backend.db import rows
from backend.studio import checksum, encode, today
from backend.team import Session, access, check
from intelligence.commercial import ID, Input, Money, Reason, cents
from reports.studio import Line, export, totals, zar

router = APIRouter(prefix="/capital")
Ref = Annotated[str, Field(min_length=1, max_length=120)]
Day = Annotated[date, Field(ge=date(1900, 1, 1), le=date(2199, 12, 31))]
categories = [
    "Software",
    "Communications",
    "Transport",
    "Advertising",
    "Equipment",
    "Labour",
    "Professional services",
    "Hosting",
    "Banking",
    "Office",
    "Other",
    "Client advertising",
]


def auth(session, right="finance"):
    c, u = access(session, "finance")
    check({"all", right} <= set(u["rights"]), "Agency financial permission required")
    return c, u


def one(c, sql, *args):
    return c.exec_driver_sql(sql, args).scalar()


def get(c, sql, *args):
    r = rows(c, sql, *args)
    check(r, "Record unavailable", 404)
    return r[0]


def valid(ok, msg="Review amount, dates or current state"):
    check(ok, msg, 409)


def log(c, u, action, target, detail=""):
    c.exec_driver_sql(
        "insert into finance_log(actor,action,target,detail) values(?,?,?,?)",
        (u["id"], action, str(target), str(detail)),
    )


def add(c, sql, *args):
    from sqlalchemy.exc import IntegrityError

    try:
        return c.exec_driver_sql(sql, args).lastrowid
    except IntegrityError:
        check(False, "Duplicate reference, period or invalid association", 409)


class Invoice(Input):
    bid: ID
    ref: Ref
    quote: ID | None = None
    contract: ID | None = None
    dated: Day
    due: Day
    terms: Reason
    notes: str = Field(default="", max_length=800)
    items: list[Line] = Field(default_factory=list, max_length=40)
    months: int = Field(default=1, ge=1, le=120)


def draft(c, u, d, plan=None):
    b = sales.business(c, u, d.bid)
    valid(not b["archived"] and d.due >= d.dated)
    brand = studio.brand(c)
    valid(not brand.vat or brand.tax_reference, "Record VAT verification first")
    if d.contract:
        valid(
            one(
                c,
                "select id from offer where id=? and bid=? and status='Accepted'",
                d.contract,
                d.bid,
            ),
            "Accepted contract required",
        )
    version = None
    if d.quote:
        valid(not d.items, "Accepted quotation supplies all items")
        q = get(
            c,
            "select s.version,e.data,e.checksum from studio s join document d on d.id=s.doc join edition e on e.doc=s.doc and e.version=s.version where d.bid=? and d.kind='Quotation' and s.state='ACCEPTED' and s.doc=?",
            d.bid,
            d.quote,
        )
        valid(checksum(q["data"]) == q["checksum"])
        version = q["version"]
        data = json.loads(q["data"])
        d.items = [Line.model_validate(x) for x in data["content"]["items"]]
        d.months = data["content"]["months"]
        valid(
            Decimal(data["brand"]["vat"]) == brand.vat,
            "Tax treatment changed. Review quotation",
        )
    t = totals(d.items, d.months, brand.vat)
    valid(
        0 < t["total"] <= 99999999999,
        "Enter non-optional charges within the invoice limit",
    )
    if d.quote:
        valid(t == data["totals"], "Quotation totals changed")
    display = brand.model_dump(mode="json", exclude={"tax_reference", "capacity"})
    snap = encode(
        dict(
            location=b["location"],
            customer=b["name"],
            brand=display,
            terms=d.terms,
            notes=d.notes,
            items=d.items and d.model_dump(mode="json")["items"],
            months=d.months,
            totals=t,
            quotation_version=version,
            quote=d.quote,
            contract=d.contract,
            dated=str(d.dated),
            due=str(d.due),
        )
    )
    doc = add(
        c,
        "insert into document(bid,kind,body,cents) values(?,'Billing draft','',?)",
        d.bid,
        t["total"],
    )
    add(
        c,
        "insert into bill(doc,bid,quote,contract,plan,period,ref,dated,due,snapshot,digest,actor) values(?,?,?,?,?,?,?,?,?,?,?,?)",
        doc,
        d.bid,
        d.quote,
        d.contract,
        plan,
        str(d.dated)[:7] if plan else None,
        d.ref,
        str(d.dated),
        str(d.due),
        snap,
        checksum(snap),
        u["id"],
    )
    if plan:
        for n in range(d.months):
            y, m = divmod(d.dated.year * 12 + d.dated.month - 1 + n, 12)
            add(
                c,
                "insert into billed_month values(?,?,?)",
                d.bid,
                str(date(y, m + 1, 1)),
                doc,
            )
    log(c, u, "Draft", doc, checksum(snap))
    return doc


@router.post("/invoice")
def invoice(d: Invoice, session: Session):
    return draft(*auth(session, "prepare_invoice"), d)


class Decision(Input):
    id: ID
    action: Literal[
        "Submit",
        "Approve",
        "Issue",
        "Cancel",
        "Verify",
        "Approve correction",
        "Approve expense",
        "Pay expense",
        "Pause",
        "Resume",
        "End",
    ]
    evidence: Reason
    paid: Day | None = None


def snapshot(b):
    valid(checksum(b["snapshot"]) == b["digest"], "Invoice integrity failure")
    return json.loads(b["snapshot"])


def decide(c, u, d):
    b = get(c, "select * from bill where doc=?", d.id)
    x = snapshot(b)
    valid(
        b["state"]
        in {
            "Submit": ["DRAFT"],
            "Approve": ["PENDING_APPROVAL"],
            "Issue": ["APPROVED"],
            "Cancel": ["DRAFT", "PENDING_APPROVAL", "APPROVED"],
        }[d.action]
    )
    if d.action in ("Approve", "Issue"):
        company = studio.brand(c)
        valid(
            company.vat == Decimal(x["brand"]["vat"])
            and (not company.vat or company.tax_reference),
            "Check current VAT settings",
        )
        if b["plan"]:
            valid(
                one(
                    c,
                    "select id from billing join client using(bid) where billing.id=? and billing.status='Active' and client.status='ACTIVE'",
                    b["plan"],
                ),
                "Inactive contract",
            )
    state = {
        "Submit": "PENDING_APPROVAL",
        "Approve": "APPROVED",
        "Issue": "ISSUED",
        "Cancel": "CANCELLED",
    }[d.action]
    issued = None
    if state == "ISSUED":
        issued = str(today())
        valid(b["dated"] <= issued, "Cannot issue a future invoice")
        c.exec_driver_sql(
            "update document set kind='Invoice',created=current_timestamp where id=?",
            (d.id,),
        )
    c.exec_driver_sql(
        "update bill set state=?,issued=? where doc=?", (state, issued, d.id)
    )
    if state == "CANCELLED":
        c.exec_driver_sql("delete from billed_month where doc=?", (d.id,))
    log(c, u, d.action, d.id, d.evidence)


def response(x, fmt):
    with studio.worker:
        return Response(
            export(x, fmt),
            media_type={"html": "text/html", "pdf": "application/pdf"}[fmt],
        )


def invoice_file(c, doc, fmt):
    b = get(c, "select * from bill where doc=?", doc)
    x = snapshot(b)
    t = x["totals"]
    body = [f"Due {b['due']} · {x['terms']}", x["notes"]]
    if x["location"]:
        body.insert(0, x["location"])
    if b["quote"]:
        body.append(f"Quotation #{b['quote']} v{x['quotation_version']}")
    if b["contract"]:
        body.append(f"Contract #{b['contract']}")
    body += [
        "## Charges · ZAR",
        *t["lines"],
        f"Agency fees over {x['months']} month(s)   {zar(t['agency'])}",
        f"Advertising   {zar(t['Advertising'])}",
        f"Third party   {zar(t['Third party'])}",
        f"VAT ({x['brand']['vat']}%)   {zar(t['tax'])}",
        "## Total payable   " + zar(t["total"]),
        x["brand"]["payment"],
    ]
    return response(
        dict(
            brand=x["brand"],
            customer=x["customer"],
            number=f"INV-{doc:06}",
            kind="Invoice",
            state=b["state"],
            created=b["dated"],
            content=dict(body="\n".join(body), expiry=None),
        ),
        fmt,
    )


@router.get("/file")
def file(session: Session, doc: ID, fmt: Literal["pdf", "html"]):
    c, u = auth(session, "export_finance")
    log(c, u, "Invoice export", doc, fmt)
    return invoice_file(c, doc, fmt)


class Receipt(Input):
    bid: ID
    doc: ID | None = None
    amount: Money
    dated: Day
    method: Literal["EFT", "Cash", "Card", "Other"]
    ref: Ref
    evidence: Reason
    notes: str = Field(default="", max_length=400)


def balance(c, doc):
    return get(
        c,
        "select *,cents-paid-credited remaining from capital_balance where doc=? and issued is not null",
        doc,
    )


@router.post("/receipt")
def receipt(d: Receipt, session: Session):
    c, u = auth(session, "record_payment")
    sales.business(c, u, d.bid)
    valid(d.amount > 0 and d.dated <= today() and (d.method != "Other" or d.notes))
    if d.doc:
        valid(balance(c, d.doc)["bid"] == d.bid)
    valid(
        not one(c, "select id from payment where reference=? collate nocase", d.ref),
        "Reference used",
    )
    i = add(
        c,
        "insert into receipt(bid,doc,amount,dated,method,ref,evidence,notes,actor) values(?,?,?,?,?,?,?,?,?)",
        d.bid,
        d.doc,
        cents(d.amount),
        str(d.dated),
        d.method,
        d.ref,
        d.evidence,
        d.notes,
        u["id"],
    )
    log(c, u, "Claim", i)
    return i


def available(c, pid):
    return get(
        c,
        "select r.bid,p.cents-coalesce((select sum(amount) from allocation where pid=p.id),0) free from net_payment p join receipt r on r.pid=p.id where p.id=?",
        pid,
    )


class Apply(Input):
    pid: ID
    doc: ID
    amount: Money
    ref: Ref


@router.post("/allocate")
def allocate(d: Apply, session: Session):
    c, u = auth(session, "verify_payment")
    a = available(c, d.pid)
    b = balance(c, d.doc)
    n = cents(d.amount)
    valid(
        a["bid"] == b["bid"] and 0 < n <= min(a["free"], b["remaining"]),
        "Check customer, unapplied funds and invoice balance",
    )
    add(
        c,
        "insert into allocation(pid,doc,amount,dated,ref) values(?,?,?,?,?)",
        d.pid,
        d.doc,
        n,
        str(today()),
        "apply:" + d.ref,
    )
    log(c, u, "Allocate", d.pid, d.ref)


def verify(c, u, d):
    r = get(c, "select * from receipt where id=? and pid is null", d.id)
    valid(
        not one(c, "select id from payment where reference=? collate nocase", r["ref"])
    )
    pid = add(
        c,
        "insert into payment(invoice,cents,reference) values(?,?,?)",
        r["doc"],
        r["amount"],
        r["ref"],
    )
    c.exec_driver_sql("update receipt set pid=? where id=?", (pid, d.id))
    if r["doc"]:
        b = balance(c, r["doc"])
        n = min(r["amount"], b["remaining"])
        if n:
            add(
                c,
                "insert into allocation(pid,doc,amount,dated,ref) values(?,?,?,?,?)",
                pid,
                r["doc"],
                n,
                str(today()),
                f"verify:{pid}",
            )
    log(c, u, "Verify", pid, d.evidence)
    return pid


class Correction(Input):
    kind: Literal["Credit", "Refund", "Reversal"]
    doc: ID | None = None
    pid: ID | None = None
    amount: Money
    ref: Ref
    reason: Reason


def correction(c, kind, doc, pid, n):
    valid(n > 0)
    if kind == "Credit":
        valid(doc and not pid)
        b = balance(c, doc)
        valid(n <= b["remaining"], "Credit exceeds balance. Reconcile any refund first")
    else:
        valid(pid)
        a = available(c, pid)
        if doc:
            valid(
                balance(c, doc)["bid"] == a["bid"]
                and n
                <= (
                    one(
                        c,
                        "select sum(amount) from allocation where pid=? and doc=?",
                        pid,
                        doc,
                    )
                    or 0
                ),
                "Exceeds allocated funds",
            )
        else:
            valid(n <= a["free"], "Specify the invoice for allocated funds")


@router.post("/adjust")
def adjust(d: Correction, session: Session):
    c, u = auth(session, "correct_finance")
    correction(c, d.kind, d.doc, d.pid, cents(d.amount))
    i = add(
        c,
        "insert into adjustment(kind,doc,pid,amount,ref,reason,actor) values(?,?,?,?,?,?,?)",
        d.kind,
        d.doc,
        d.pid,
        cents(d.amount),
        d.ref,
        d.reason,
        u["id"],
    )
    log(c, u, "Correction draft", i)
    return i


def approve_adjustment(c, u, d):
    a = get(c, "select * from adjustment where id=? and approved is null", d.id)
    correction(c, a["kind"], a["doc"], a["pid"], a["amount"])
    if a["doc"] and a["pid"]:
        add(
            c,
            "insert into allocation(pid,doc,amount,dated,ref) values(?,?,?,?,?)",
            a["pid"],
            a["doc"],
            -a["amount"],
            str(today()),
            f"adjust:{d.id}",
        )
    c.exec_driver_sql(
        "update adjustment set approved=? where id=?", (str(today()), d.id)
    )
    log(c, u, d.action, d.id, d.evidence)


class Expense(Input):
    bid: ID | None = None
    category: Ref
    amount: Money
    dated: Day
    supplier: Ref
    purpose: Reason
    ref: Ref
    recurring: bool = False
    service: Ref | None = None
    hours: Money | None = None


@router.post("/expense")
def expense(d: Expense, session: Session):
    c, u = auth(session, "record_expense")
    valid(
        d.amount > 0
        and d.dated <= today()
        and d.category in categories
        and (d.bid or d.category != "Client advertising")
    )
    valid(
        not (d.service or d.hours is not None) or d.bid,
        "Assign direct costs to a business",
    )
    if d.bid:
        sales.business(c, u, d.bid)
    i = add(
        c,
        "insert into spend(bid,category,amount,dated,supplier,purpose,ref,recurring,actor) values(?,?,?,?,?,?,?,?,?)",
        d.bid,
        d.category,
        cents(d.amount),
        str(d.dated),
        d.supplier,
        d.purpose,
        d.ref,
        d.recurring,
        u["id"],
    )
    c.exec_driver_sql(
        "update spend set service=?,hours=? where id=?",
        (d.service, str(d.hours) if d.hours is not None else None, i),
    )
    log(c, u, "Expense", i)
    return i


@router.post("/decision")
def decision(d: Decision, session: Session):
    a = d.action
    right = {
        "Submit": "prepare_invoice",
        "Verify": "verify_payment",
        "Approve expense": "approve_expense",
        "Pay expense": "approve_expense",
        "Pause": "budgets",
        "Resume": "budgets",
        "End": "budgets",
    }.get(a, "approve_invoice")
    c, u = auth(session, right)
    if a == "Verify":
        return verify(c, u, d)
    if a == "Approve correction":
        auth(session, "correct_finance")
        return approve_adjustment(c, u, d)
    if a in ("Submit", "Approve", "Issue", "Cancel"):
        return decide(c, u, d)
    if a in ("Pause", "Resume", "End"):
        p = get(c, "select * from billing where id=?", d.id)
        valid(
            p["status"] != "Cancelled"
            and (a == "End" or (a == "Resume") == (p["status"] == "Paused"))
        )
        c.exec_driver_sql(
            "update billing set status=? where id=?",
            ({"Pause": "Paused", "Resume": "Active", "End": "Cancelled"}[a], d.id),
        )
    else:
        s = get(c, "select * from spend where id=?", d.id)
        if a == "Approve expense":
            valid(not s["approved"])
            c.exec_driver_sql(
                "update spend set approved=? where id=?", (str(today()), d.id)
            )
        else:
            valid(
                s["approved"]
                and not s["paid"]
                and d.paid
                and s["dated"] <= str(d.paid) <= str(today())
            )
            c.exec_driver_sql("update spend set paid=? where id=?", (str(d.paid), d.id))
    log(c, u, a, d.id, d.evidence)


class Budget(Input):
    month: Day
    category: Ref
    amount: Money


@router.post("/budget")
def budget(d: Budget, session: Session):
    c, u = auth(session, "budgets")
    valid(d.category in categories and d.month.day == 1)
    c.exec_driver_sql(
        "insert into budget values(?,?,?) on conflict(month,category) do update set amount=excluded.amount",
        (str(d.month), d.category, cents(d.amount)),
    )
    log(c, u, "Budget", d.category, d.model_dump_json())


class Opening(Input):
    amount: Decimal = Field(max_digits=11, decimal_places=2)


@router.post("/opening")
def opening(d: Opening, session: Session):
    c, u = access(session, owner=True)
    add(c, "insert into opening values(1,?)", cents(d.amount))
    log(c, u, "Opening before first transaction", 1, cents(d.amount))


class Plan(Input):
    bid: ID
    ref: Ref
    first: Day
    last: Day
    monthly: Money
    setup: Money = Decimal(0)
    service: Ref
    days: int = Field(default=14, ge=0, le=120)
    interval: int = Field(default=1, ge=1, le=12)
    agreement: Reason


@router.post("/plan")
def plan(d: Plan, session: Session):
    c, u = auth(session, "budgets")
    auth(session, "prepare_invoice")
    b = get(
        c,
        "select l.* from client l join offer o on o.id=l.offer where l.bid=? and l.status='ACTIVE' and o.status='Accepted'",
        d.bid,
    )
    valid(
        b["start"] <= str(d.first) <= str(d.last) <= b["renewal"]
        and d.monthly > 0
        and d.first.day == 1,
        "Choose a first-of-month period within an active accepted contract",
    )
    valid(
        not one(
            c,
            "select doc from billed_month where bid=? and month between ? and ?",
            d.bid,
            str(d.first),
            str(d.last),
        ),
        "Amendment overlaps an existing invoice period",
    )
    i = add(
        c,
        "insert into billing(bid,first,last,next,terms,data,ref) values(?,?,?,?,?,?,?)",
        d.bid,
        str(d.first),
        str(d.last),
        str(d.first),
        d.days,
        d.model_dump_json(),
        d.ref,
    )
    log(c, u, "Billing schedule", i, d.ref)
    return i


def recurring(c, u):
    docs = []
    for b in rows(
        c,
        """select p.*,l.offer,l.renewal from billing p join client l using(bid) where p.status='Active' and l.status='ACTIVE' and p.next<=? and p.next<=p.last and p.next<=l.renewal order by p.next,p.id limit 10""",
        str(today()),
    ):
        p = Plan.model_validate_json(b["data"])
        day = date.fromisoformat(b["next"])
        valid(not day < p.first)
        last = min(p.last, date.fromisoformat(b["renewal"]))
        months = min(
            p.interval, (last.year - day.year) * 12 + last.month - day.month + 1
        )
        y, m = divmod(day.year * 12 + day.month - 1 + months, 12)
        items = [Line(kind="Monthly", label=p.service, unit=p.monthly)]
        if day == p.first and p.setup:
            items.append(Line(label="Implementation", unit=p.setup))
        d = Invoice(
            bid=p.bid,
            contract=b["offer"],
            ref=f"cycle-{b['id']}-{day}",
            dated=day,
            due=day + timedelta(days=p.days),
            terms=p.agreement,
            months=months,
            items=items,
        )
        docs.append(draft(c, u, d, b["id"]))
        c.exec_driver_sql(
            "update billing set next=? where id=?", (str(date(y, m + 1, 1)), b["id"])
        )
    return {"drafts": docs}


# All report amounts are integer cents. Closing balances use a separate as-of date.
def register(c, end):
    data = rows(
        c,
        """select b.doc,b.bid,b.dated,b.issued,b.due,b.state,d.cents,b.quote,b.contract,b.ref,
        coalesce((select sum(amount) from allocation a where a.doc=b.doc and a.dated<=?),0) paid,
        coalesce((select sum(amount) from adjustment a where a.doc=b.doc and kind='Credit' and approved<=?),0) credited
        from bill b join document d on d.id=b.doc where b.issued<=? or b.issued is null order by b.doc desc""",
        end,
        end,
        end,
    )
    for r in data:
        r.update(balance=None, age=None)
        if not r["issued"]:
            continue
        n = r["balance"] = r["cents"] - r["paid"] - r["credited"]
        late = (date.fromisoformat(end) - date.fromisoformat(r["due"])).days
        if not n:
            r["state"] = "CREDITED" if r["credited"] else "PAID"
        else:
            r["state"] = (
                "OVERDUE" if late > 0 else "PARTIALLY_PAID" if r["paid"] else "ISSUED"
            )
            r["age"] = (
                "Not yet due"
                if late <= 0
                else "1–30"
                if late <= 30
                else "31–60"
                if late <= 60
                else "61–90"
                if late <= 90
                else "91+"
            )
    return data


cash_sql = """select dated,amount receipts,0 refunds,0 reversals,0 expenses,0 funded from receipt where pid is not null
union all select approved,0,case when kind='Refund' then amount else 0 end,case when kind='Reversal' then amount else 0 end,0,0 from adjustment where approved is not null and pid is not null
union all select paid,0,0,0,case when category!='Client advertising' then amount else 0 end,case when category='Client advertising' then amount else 0 end from spend where paid is not null"""


def money_flow(c, start, end):
    data = rows(
        c,
        f"""select dated,sum(receipts) receipts,sum(refunds) refunds,sum(reversals) reversals,sum(expenses) expenses,sum(funded) funded from ({cash_sql}) where dated between ? and ? group by dated order by dated""",
        start,
        end,
    )
    for r in data:
        r["movement"] = (
            r["receipts"] - r["refunds"] - r["reversals"] - r["expenses"] - r["funded"]
        )
    opening = one(c, "select amount from opening")
    if opening is not None:
        opening += one(
            c,
            f"select coalesce(sum(receipts-refunds-reversals-expenses-funded),0) from ({cash_sql}) where dated<?",
            start,
        )
    summary = {
        k: sum(r[k] for r in data)
        for k in ("receipts", "refunds", "reversals", "expenses", "funded", "movement")
    }
    return data, dict(
        **summary,
        opening=opening,
        closing=None if opening is None else opening + summary["movement"],
    )


def budgets(c, start, end):
    result = rows(
        c,
        """with actual as (select substr(dated,1,7)||'-01' month,category,sum(amount) incurred from spend where approved is not null group by 1,2),
    pairs as (select month,category from budget union select month,category from actual union select ?,'Software')
    select p.month,p.category,b.amount planned,coalesce(a.incurred,0) incurred from pairs p left join budget b using(month,category) left join actual a using(month,category) where p.month between ? and ? order by p.month desc,p.category""",
        end[:7] + "-01",
        start[:7] + "-01",
        end,
    )
    for r in result:
        if r["category"] == "Software" and r["planned"] is None:
            r["planned"] = 0
        n = r["planned"]
        r.update(
            remaining=None if n is None else n - r["incurred"],
            utilisation_pct=str(round(Decimal(100) * r["incurred"] / n, 2))
            if n
            else None,
            warning="Unbudgeted"
            if n is None
            else "Over budget"
            if r["incurred"] > n
            else "",
        )
    return result


def overview(c, start, end):
    _, flow = money_flow(c, start, end)
    t = get(
        c,
        """select coalesce(sum(d.cents),0) invoiced,coalesce(sum(json_extract(snapshot,'$.totals.agency')),0) agency,
    coalesce(sum(json_extract(snapshot,'$.totals.Advertising')),0) advertising,coalesce(sum(json_extract(snapshot,'$.totals.Third party')),0) third_party,
    coalesce(sum(json_extract(snapshot,'$.totals.tax')),0) tax from bill b join document d on b.doc=d.id where issued between ? and ?""",
        start,
        end,
    )

    def total(sql, *args):
        return one(c, "select coalesce(sum(amount),0) from " + sql, *args)

    t.update(
        credits=total(
            "adjustment where kind='Credit' and approved between ? and ?", start, end
        ),
        incurred=total(
            "spend where approved is not null and category!='Client advertising' and dated between ? and ?",
            start,
            end,
        ),
        outstanding=sum(r["balance"] or 0 for r in register(c, end)),
        unallocated=total("receipt where pid is not null and dated<=?", end)
        - total("allocation where dated<=?", end)
        - total("adjustment where pid is not null and approved<=?", end),
    )
    return t | flow


def executive(c, start, end):
    result = overview(c, start, end)
    for key, expr in {
        "discovered_in_period": "business where date(created,'+2 hours') between ? and ?",
        "audits_in_period": "audit where state='COMPLETED' and date(finished,'+2 hours') between ? and ?",
        "verified_findings_now": "observation where json_extract(data,'$.state')='Verified'",
        "verified_businesses_now": "lead_review where json_extract(data,'$.verified')=1",
        "research_now": "business b left join lead_snapshot s on s.bid=b.id where s.bid is null or json_extract(s.data,'$.state') in ('Research required','Insufficient evidence')",
        "qualified_now": "lead_snapshot where json_extract(data,'$.state') in ('Qualified','High-priority opportunity','Ready for proposal review')",
        "contracts_now": "client",
        "active_clients_now": "client where status='ACTIVE'",
        "won_now": "business where stage in ('Closed won','Active client')",
        "lost_now": "business where stage='Closed lost'",
        "workflows_now": "flow where active",
        "completed_runs_now": "flight where state='COMPLETED'",
        "failed_runs_now": "flight where state in ('FAILED','COMPLETED_WITH_ERRORS')",
        "approvals_now": "flight where state='WAITING_APPROVAL'",
        "assigned_now": "work where employee is not null",
        "tasks_done_now": "work where state='COMPLETED'",
        "overdue_tasks_now": "work where due<unixepoch() and state in ('PENDING','IN_PROGRESS','BLOCKED')",
    }.items():
        result[key] = one(
            c, "select count(*) from " + expr, *([start, end] if "?" in expr else [])
        )
    result.update(
        get(
            c,
            "select count(*) open_now,sum(estimate) pipeline_estimate from sales_opportunity join business on bid=business.id where not archived and stage not in ('Closed won','Closed lost','Dormant','Disqualified','Active client')",
        )
    )
    result["contract_value"] = one(
        c, "select sum(cents) from client l join offer o on l.offer=o.id"
    )
    result["last_backup"] = one(
        c, "select datetime(max(created),'unixepoch','+2 hours') from snapshot_history"
    )
    closed = result["won_now"] + result["lost_now"]
    result["win_pct_closed"] = (
        str(round(Decimal(100) * result["won_now"] / closed, 2)) if closed else None
    )
    return result


def profitability(c, start, end):
    data = rows(
        c,
        """with income as (select bid,sum(json_extract(snapshot,'$.totals.agency')) agency from bill where issued between ? and ? group by bid),
    costs as (select bid,sum(amount) direct from spend where approved is not null and bid is not null and category!='Client advertising' and dated between ? and ? group by bid)
    select i.bid,i.agency,k.direct from income i left join costs k using(bid)""",
        start,
        end,
        start,
        end,
    )
    for x in data:
        uncertain = one(
            c,
            "select count(*) from adjustment a join bill b on b.doc=a.doc where b.bid=? and a.kind='Credit' and a.approved<=?",
            x["bid"],
            end,
        )
        n = None if x["direct"] is None or uncertain else x["agency"] - x["direct"]
        x.update(
            estimated_profit=n,
            margin_pct=str(round(Decimal(100) * n / x["agency"], 2))
            if n is not None and x["agency"]
            else None,
        )
    return data


def services(c, start, end):
    groups = {}

    def group(label):
        return groups.setdefault(
            label, dict(service=label, agency=0, direct=None, labour=None, hours=None)
        )

    for b in rows(
        c, "select snapshot,digest from bill where issued between ? and ?", start, end
    ):
        x = snapshot(b)
        for line in x["items"]:
            if line["optional"] or line["kind"] not in ("Setup", "Monthly"):
                continue
            amount = cents(line["unit"]) * line["quantity"] - cents(line["discount"])
            group(line["label"])["agency"] += amount * (
                x["months"] if line["kind"] == "Monthly" else 1
            )
    for s in rows(
        c,
        "select amount,category,service,hours from spend where approved is not null and service is not null and category!='Client advertising' and dated between ? and ?",
        start,
        end,
    ):
        g = group(s["service"])
        g["direct"] = (g["direct"] or 0) + s["amount"]
        if s["category"] == "Labour":
            g["labour"] = (g["labour"] or 0) + s["amount"]
        if s["hours"] is not None:
            g["hours"] = str(Decimal(g["hours"] or 0) + Decimal(s["hours"]))
    credits = one(
        c, "select count(*) from adjustment where kind='Credit' and approved<=?", end
    )
    for g in groups.values():
        g["estimated_profit"] = (
            None if credits or g["direct"] is None else g["agency"] - g["direct"]
        )
    return list(groups.values())


class Scenario(Input):
    name: Literal["Conservative", "Base", "Optimistic"]
    customers: int = Field(ge=0, le=100000)
    monthly: Money
    retention: int = Field(ge=0, le=100)
    collection: int = Field(ge=0, le=100)
    operating: Money
    delivery_per_client: Money
    acquisition: Money
    months: int = Field(ge=1, le=60)


@router.post("/scenario")
def scenario(d: Scenario, session: Session):
    c, u = auth(session, "budgets")
    n = Decimal(d.customers)
    gross = collected = 0
    cost = cents(d.acquisition)
    for _ in range(d.months):
        gross += cents(n * d.monthly)
        collected += cents(n * d.monthly * d.collection / 100)
        cost += cents(d.operating + n * d.delivery_per_client)
        n = n * d.retention / 100
    margin = d.monthly * d.collection / 100 - d.delivery_per_client
    data = dict(
        hypothetical=d.name,
        months=d.months,
        revenue=gross,
        expenses=cost,
        movement=collected - cost,
        monthly_break_even_clients=int(
            (d.operating / margin).to_integral_value(rounding=ROUND_CEILING)
        )
        if margin > 0
        else None,
        inputs=d.model_dump_json(),
    )
    i = add(c, "insert into scenario(data) values(?)", encode(data))
    log(c, u, "Scenario", i)
    return data


views = [
    "Overview",
    "Invoices",
    "Payments",
    "Allocations",
    "Corrections",
    "Expenses",
    "Receivables",
    "Recurring",
    "Budgets",
    "Cash flow",
    "Executive",
    "Workload",
    "Profitability",
    "Services",
    "Scenarios",
    "History",
    "Saved reports",
]


def report(c, name, start, end):
    if name == "Overview":
        return [overview(c, start, end)]
    if name == "Executive":
        return [executive(c, start, end)]
    if name == "Workload":
        return rows(
            c,
            "select employee,count(*) open_tasks from work where state not in ('COMPLETED','CANCELLED') group by employee",
        )
    if name == "Services":
        return services(c, start, end)
    if name == "Profitability":
        return profitability(c, start, end)
    if name == "Scenarios":
        return [
            json.loads(x["data"])
            for x in rows(c, "select data from scenario order by id desc")
        ]
    if name == "Invoices":
        return [r for r in register(c, end) if not r["issued"] or r["issued"] >= start]
    if name == "Receivables":
        return [r for r in register(c, end) if r["balance"]]
    if name == "Payments":
        return rows(
            c,
            """select r.id,r.bid,r.doc,r.pid,r.dated,r.method,r.amount,r.ref,r.evidence,r.notes,r.actor,
        case when pid is null then 'Unverified' else 'Verified' end status,
        case when pid is not null then amount-coalesce((select sum(amount) from allocation where pid=r.pid),0)-coalesce((select sum(amount) from adjustment where pid=r.pid and approved is not null),0) end free_now
        from receipt r where dated between ? and ? order by r.id desc""",
            start,
            end,
        )
    if name == "Allocations":
        return rows(
            c,
            "select * from allocation where dated between ? and ? order by id desc",
            start,
            end,
        )
    if name == "Corrections":
        return rows(
            c,
            "select * from adjustment where approved is null or approved between ? and ? order by id desc",
            start,
            end,
        )
    if name == "Expenses":
        return rows(
            c,
            "select * from spend where dated between ? and ? order by id desc",
            start,
            end,
        )
    if name == "Recurring":
        return rows(
            c,
            "select p.*,l.renewal,l.status client_status from billing p join client l using(bid) order by p.id desc",
        )
    if name == "Budgets":
        return budgets(c, start, end)
    if name == "Cash flow":
        return money_flow(c, start, end)[0]
    if name == "History":
        return rows(
            c,
            "select * from finance_log where date(created,'+2 hours') between ? and ? order by id desc",
            start,
            end,
        )
    if name == "Saved reports":
        return [
            dict(kind=r["kind"], period=r["period"], **json.loads(r["data"]))
            for r in rows(c, "select * from capital_report order by period desc")
        ]
    check(False, "Unknown report", 404)


def permit(session, name):
    return auth(
        session,
        {
            "Services": "profitability",
            "Profitability": "profitability",
            "Scenarios": "budgets",
            "Budgets": "budgets",
            "History": "approve_invoice",
            "Saved reports": "export_finance",
        }.get(name, "finance"),
    )


@router.get("/config")
def config(session: Session):
    c, u = auth(session)
    return dict(
        day=today(),
        categories=categories,
        views=[
            v
            for v in views
            if {
                "Services": "profitability",
                "Profitability": "profitability",
                "Scenarios": "budgets",
                "Budgets": "budgets",
                "History": "approve_invoice",
                "Saved reports": "export_finance",
            }.get(v, "finance")
            in u["rights"]
        ],
        rights=u["rights"],
        owner=u["id"] == 1,
    )


def clean(v):
    s = str(v) if v is not None else ""
    return (
        "'" + s
        if s.lstrip().startswith(("=", "+", "-", "@"))
        or s.startswith(("\r", "\n", "\t"))
        else s
    )


amounts = set(
    "amount cents invoiced agency advertising third_party tax credits incurred outstanding unallocated receipts refunds reversals expenses funded movement opening closing paid credited balance free_now planned remaining direct estimated_profit revenue pipeline_estimate contract_value labour".split()
)


@router.get("/report")
def view(
    session: Session,
    name: str,
    start: Day,
    end: Day,
    offset: int = Query(default=0, ge=0),
    q: str = "",
    fmt: Literal["json", "pdf", "html", "csv"] = "json",
):
    c, u = permit(session, name)
    valid(start <= end <= today(), "Choose a period ending today or earlier")
    if fmt != "json":
        auth(session, "export_finance")
    data = report(c, name, str(start), str(end))
    if q:
        data = [r for r in data if q.lower() in " ".join(map(str, r.values())).lower()]
    if fmt == "json":
        return dict(
            total=len(data), rows=data[offset : offset + 25], amounts=sorted(amounts)
        )
    valid(data and offset < len(data), "No matching records")
    log(c, u, "Report export", name, fmt)
    safe = [
        {
            k: v
            for k, v in r.items()
            if k
            not in (
                "notes",
                "evidence",
                "reason",
                "detail",
                "data",
                "inputs",
                "purpose",
                "supplier",
                "ref",
            )
        }
        for r in data
    ]
    if fmt == "csv":
        f = StringIO()
        writer = csv.writer(f)
        keys = list(dict.fromkeys(k for row in safe for k in row))
        writer.writerow(
            [
                k
                + (
                    "_cents"
                    if k in amounts and not (k == "paid" and name == "Expenses")
                    else ""
                )
                for k in keys
            ]
        )
        for r in safe:
            writer.writerow(
                [
                    v if isinstance(v, int) else clean(v)
                    for v in (r.get(k) for k in keys)
                ]
            )
        return Response(f.getvalue().encode("utf-8-sig"), media_type="text/csv")
    body = [f"Management report · ZAR · {start} to {end} · Unaudited"]
    for r in safe[offset : offset + 25]:
        body.append(
            " · ".join(
                f"{k} {zar(v) if k in amounts and isinstance(v, int) else v if v is not None else '—'}"
                for k, v in r.items()
            )
        )
    return response(
        dict(
            brand=studio.brand(c).model_dump(),
            customer="Internal management",
            number=f"{offset + 1}–{min(offset + 25, len(data))} of {len(data)}",
            kind=name,
            state="Internal",
            created=str(today()),
            content=dict(body="\n\n".join(body), expiry=None),
        ),
        fmt,
    )


def automate(c, u, code):
    from automation.pilot import notify

    day = today()
    end = str(day)
    start = str(day.replace(day=1))
    if code == "F01":
        return recurring(c, u)
    if code in ("F07", "F08"):
        if code == "F07":
            last = day.replace(day=1) - timedelta(days=1)
            start, end = str(last.replace(day=1)), str(last)
        data = (overview if code == "F07" else executive)(c, start, end)
        c.exec_driver_sql(
            "insert or ignore into capital_report values(?,?,?)",
            (end, code, encode(data)),
        )
        return {"saved_period": end}
    if code in ("F02", "F03"):
        keys = [
            str(r["doc"])
            for r in register(c, end)
            if r["balance"] and (r["due"] == end if code == "F02" else r["due"] < end)
        ]
    elif code == "F04":
        keys = [
            str(r["id"])
            for r in report(c, "Payments", "1900-01-01", end)
            if not r["pid"] or r["free_now"]
        ]
    elif code == "F05":
        keys = [r["category"] for r in budgets(c, start, end) if r["warning"]]
    else:
        keys = [
            str(r["id"]) for r in rows(c, "select id from spend where approved is null")
        ]
    for k in keys[:100]:
        notify(c, f"{code}:{end}:{k}", f"Capital {code} · review {k}")
    return {"attention": len(keys), "notifications_checked": min(100, len(keys))}


@router.get("/preview")
def preview(session: Session, doc: ID):
    c, u = auth(session)
    x = snapshot(get(c, "select * from bill where doc=?", doc))
    x["brand"].pop("logo", None)
    return x


class Historical(Input):
    doc: ID
    payment: ID | None = None
    amount: Money
    reason: Reason
    ref: Ref


@router.post("/historical")
def historical(d: Historical, session: Session):
    c, u = access(session, owner=True)
    b = get(c, "select * from historical_balance where id=?", d.doc)
    n = cents(d.amount)
    if d.payment:
        limit = one(
            c,
            "select cents-coalesce((select sum(amount) from historical_adjustment where payment=p.id),0) from payment p where id=? and invoice=?",
            d.payment,
            d.doc,
        )
    else:
        limit = b["cents"] - b["credits"] - b["recorded"] + b["reversed"]
    valid(limit and 0 < n <= limit, "Correction exceeds historical balance")
    i = add(
        c,
        "insert into historical_adjustment(doc,payment,amount,reason,ref,actor) values(?,?,?,?,?,?)",
        d.doc,
        d.payment,
        n,
        d.reason,
        d.ref,
        u["id"],
    )
    log(c, u, "Historical correction", i, d.model_dump_json())
    return i
