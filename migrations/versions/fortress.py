"""Close retired write paths without assigning status to historical records."""

from alembic import op

revision = "009"
down_revision = "008"


def upgrade():
    c = op.get_bind()
    for sql in [
        """create table historical_adjustment(id integer primary key,doc integer not null references document,payment integer references payment,amount integer not null check(amount>0),reason text not null,ref text unique collate nocase,actor integer not null references employee,created text default current_timestamp)""",
        "create index historical_doc on historical_adjustment(doc)",
        """create view historical_balance as select d.id,d.bid,d.cents,
        coalesce((select sum(cents) from payment where invoice=d.id),0) recorded,
        coalesce((select sum(amount) from historical_adjustment where doc=d.id and payment is null),0) credits,
        coalesce((select sum(amount) from historical_adjustment where doc=d.id and payment is not null),0) reversed
        from document d where kind='Invoice' and not exists(select 1 from bill where doc=d.id)""",
        """create view verified_payment as select p.* from net_payment p join receipt r on p.id=r.pid""",
        """create trigger retire_invoice before insert on document when new.kind='Invoice'
        begin select raise(abort,'Use Capital');end""",
        """create trigger historical_lock before update on document when old.kind='Invoice'
        begin select raise(abort,'Immutable invoice');end""",
        """create trigger payment_lock before update on payment begin select raise(abort,'Use a correction');end""",
        """create trigger payment_keep before delete on payment begin select raise(abort,'Use a correction');end""",
        """create trigger receipt_required before insert on payment when not exists(select 1 from receipt where ref=new.reference and amount=new.cents and doc is new.invoice and pid is null)
        begin select raise(abort,'Missing claim');end""",
        "update lead_snapshot set checked='1900-01-01'",
    ]:
        c.exec_driver_sql(sql)
