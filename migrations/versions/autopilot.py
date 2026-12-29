"""Workflow jobs share the original queue."""

from alembic import op

revision = "007"
down_revision = "006"


def upgrade():
    c = op.get_bind()
    for sql in [
        "create table pilot(id integer primary key check(id=1),mode text default 'Active',limits text default '{}',internal integer default 0)",
        "insert into pilot(id) values(1)",
        "create table flow(id integer primary key,version integer,active integer,trigger text,next integer,actor integer references employee,created integer default (unixepoch()))",
        "create table revision(flow integer references flow,version integer,data text,created integer default (unixepoch()),primary key(flow,version))",
        "create table signal(id integer primary key,flow integer,version integer,kind text,bid integer references business on delete set null,origin text,created integer default (unixepoch()),processed integer default 0,unique(flow,origin),foreign key(flow,version) references revision)",
        "create index signal_due on signal(processed,id)",
        "create table flight(id integer primary key references job,flow integer,version integer,actor integer references employee,origin text,state text,created integer default (unixepoch()),started integer,finished integer,unique(flow,origin),foreign key(flow,version) references revision)",
        "create index flow_history on flight(flow,state,id)",
        "create table checkpoint(id integer primary key,run integer references flight,bid integer references business on delete set null,position integer,action text,state text default 'PENDING',attempts integer default 0,started integer,finished integer,result text,error text,approval text,backup_key text default (lower(hex(randomblob(16)))),audit integer references audit on delete set null,unique(run,bid,position))",
        "create index step_queue on checkpoint(run,state,id)",
        "create index step_audit on checkpoint(audit)",
        "create table flight_event(id integer primary key,run integer references flight,step integer references checkpoint,state text,message text,actor integer references employee,created integer default (unixepoch()))",
        "create index flight_log on flight_event(run,id)",
        "create table notice(id integer primary key,key text unique,message text,status text default 'Unread',created integer default (unixepoch()))",
        "create table snapshot_history(step integer primary key references checkpoint,filename text unique,bytes integer,created integer default (unixepoch()))",
        "create table resource_sample(id integer primary key,created integer default (unixepoch()),rss integer,available integer)",
        "create table domain_limit(host text primary key,seen integer)",
    ]:
        c.exec_driver_sql(sql)
    for kind, table, verb, bid, condition in [
        ("Created", "business", "insert", "new.id", "1"),
        ("Updated", "business", "update", "new.id", "1"),
        (
            "Audit",
            "audit",
            "update of state",
            "new.bid",
            "new.state in ('COMPLETED','PARTIAL') and old.state!=new.state and not exists(select 1 from checkpoint where audit=new.id)",
        ),
        ("Score", "activity", "insert", "new.bid", "new.kind='Score'"),
        (
            "Qualification",
            "commercial_event",
            "insert",
            "new.bid",
            "new.kind='Qualification' and json_extract(new.detail,'$.state') is not json_extract(new.detail,'$.previous')",
        ),
        ("Stage", "business", "update of stage", "new.id", "new.stage!=old.stage"),
        (
            "Approved",
            "studio",
            "update of state",
            "(select bid from document where id=new.doc)",
            "new.state='APPROVED' and old.state!=new.state",
        ),
        (
            "Expired",
            "studio",
            "update of state",
            "(select bid from document where id=new.doc)",
            "new.state='EXPIRED' and old.state!=new.state",
        ),
        (
            "Task",
            "work",
            "update of state",
            "new.bid",
            "new.state='COMPLETED' and old.state!=new.state and new.bid is not null",
        ),
        ("Client", "client", "insert", "new.bid", "1"),
    ]:
        c.exec_driver_sql(f"""create trigger pilot_{kind} after {verb} on {table}
        when (select internal from pilot)=0 and ({condition}) begin
        insert into signal(flow,version,kind,bid,origin)
        select id,version,'{kind}',{bid},lower(hex(randomblob(16))) from flow where active and trigger='{kind}'; end""")
