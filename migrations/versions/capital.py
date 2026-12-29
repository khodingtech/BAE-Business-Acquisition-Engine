"""Capital extends shared document and verified payment numbers."""

from alembic import op

revision = "008"
down_revision = "007"


def upgrade():
    c = op.get_bind()
    for sql in [
        """create table billing(id integer primary key,bid integer references client,first text,last text,next text,terms integer,data text,status text default 'Active',ref text unique collate nocase)""",
        "create unique index active_billing on billing(bid) where status!='Cancelled'",
        """create table bill(doc integer primary key references document,bid integer not null references business,quote integer references studio(doc),contract integer references offer,plan integer references billing,period text,ref text unique collate nocase,dated text,due text,state text default 'DRAFT',issued text,snapshot text,digest text,actor integer references employee)""",
        "create unique index bill_period on bill(bid,period) where period is not null and state!='CANCELLED'",
        "create unique index bill_quote on bill(quote) where state!='CANCELLED'",
        "create table billed_month(bid integer references business,month text,doc integer references bill,primary key(bid,month))",
        "create index bill_due on bill(issued,due)",
        """create table receipt(id integer primary key,bid integer references business,doc integer references bill,amount integer check(amount>0),dated text,method text,ref text unique collate nocase,evidence text,notes text,actor integer references employee,pid integer unique references payment)""",
        """create table allocation(id integer primary key,pid integer references payment,doc integer references bill,amount integer check(amount!=0),dated text,ref text unique collate nocase)""",
        "create index applied on allocation(doc,dated)",
        "create index used on allocation(pid)",
        """create table adjustment(id integer primary key,kind text,doc integer references bill,pid integer references receipt(pid),amount integer check(amount>0),ref text unique collate nocase,reason text,approved text,actor integer references employee)""",
        "create index credit on adjustment(doc,approved)",
        "create index returned on adjustment(pid,approved)",
        """create table spend(id integer primary key,bid integer references business,category text,amount integer check(amount>0),dated text,supplier text,service text,hours text,purpose text,ref text unique collate nocase,recurring integer,approved text,paid text,actor integer references employee)""",
        "create index expense_month on spend(dated,category)",
        "create table budget(month text,category text,amount integer check(amount>=0),primary key(month,category))",
        "create table opening(id integer primary key check(id=1),amount integer)",
        "create table finance_log(id integer primary key,actor integer references employee,action text,target text,detail text,created text default current_timestamp)",
        "create table capital_report(period text,kind text,data text,primary key(period,kind))",
        "create table scenario(id integer primary key,data text)",
        """create view capital_balance as select b.doc,b.bid,b.state,b.dated,b.due,b.issued,d.cents,
        coalesce((select sum(amount) from allocation a where a.doc=b.doc),0) paid,
        coalesce((select sum(amount) from adjustment a where a.doc=b.doc and kind='Credit' and approved is not null),0) credited
        from bill b join document d on d.id=b.doc""",
        """create view net_payment as select p.id,p.invoice,p.cents-coalesce((select sum(amount) from adjustment a where a.pid=p.id and approved is not null),0) cents,p.created from payment p""",
        """create trigger lock_bill before update on bill when old.issued is not null begin select raise(abort,'Issued invoice');end""",
        """create trigger lock_doc before update on document when exists(select 1 from bill where doc=old.id and issued is not null) begin select raise(abort,'Issued invoice');end""",
    ]:
        c.exec_driver_sql(sql)
