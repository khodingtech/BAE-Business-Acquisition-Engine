"""One fail-closed decision for a business, optionally bound to an exact CRM channel."""

from backend.db import rows
from intelligence.commercial import last


def channel(c, bid, contact=None, preference=None, customer=False):
    review = last(c, "lead_review", bid)
    if (
        review.get("suppressed")
        or review.get("permission") == "Denied"
        or review.get("preference") == "None"
        or review.get("disposition") in ("Disqualified", "Dormant")
    ):
        return None
    if review and review.get("permission") != "Consent":
        return None
    if review and not review.get("permission_reference"):
        return None
    choices = rows(
        c,
        """select h.* from channel h join business b on b.id=h.bid join sales_opportunity o on o.bid=b.id
        join scoring_rule s on s.version=(select max(version) from scoring_rule)
        left join lead_review r on r.bid=b.id
        where h.bid=? and (? is null or h.id=?) and (? is null or h.preference=?)
        and (?='Unknown' or h.preference=?) and not h.archived and not o.archived and not o.paused
        and (b.stage not in ('Closed won','Closed lost','Dormant','Disqualified','Active client')
             or (? and b.stage in ('Closed won','Active client') and exists(select 1 from client where bid=b.id and status in ('ACTIVE','ONBOARDING','AT_RISK'))))
        and not exists(select 1 from suppression where bid=b.id)
        and h.permission='Consent' and trim(h.source)!='' and trim(h.proof)!=''
        and (h.preference='In-person' or (h.preference='Email' and h.email!='') or (h.preference in ('Phone','SMS','WhatsApp') and h.phone!=''))
        and h.verified between date('now','+2 hours','-'||s.days||' days') and date('now','+2 hours')
        and (r.bid is null or r.created between datetime('now','-'||s.days||' days') and current_timestamp)
        order by h.id limit 1""",
        bid,
        contact,
        contact,
        preference,
        preference,
        review.get("preference", "Unknown"),
        review.get("preference", "Unknown"),
        int(customer),
    )
    return choices[0] if choices else None


def permitted(c, bid):
    return bool(channel(c, bid))


def follow_up(c, bid, employee):
    if not permitted(c, bid):
        return False
    return bool(
        rows(
            c,
            """select e.id from employee e join sales_opportunity o on o.bid=?
    where e.id=? and e.status='Active' and e.reset=0 and
    (e.id=1 or ((o.rep=e.id or exists(select 1 from grant_role where role=e.role and permission='all')
    or exists(select 1 from client where bid=o.bid and manager=e.id))
    and (select count(*) from grant_role where role=e.role and permission in ('sell','tasks'))=2))""",
            bid,
            employee,
        )
    )
