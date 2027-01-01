import textwrap
from reports.pages import Pages


def line(value, style="BodyText"):
    return (
        str(value),
        {"Heading1": 18, "Heading2": 14, "Heading3": 12, "BodyText": 10}[style],
    )


def compose(flow):
    doc = Pages()
    y = 752
    for value, size in flow:
        if not value:
            y -= size
            continue
        doc.style(size, size > 10)
        doc.colour("#106956" if size == 18 else "#101525")
        for row in textwrap.wrap(value, width=round(690 / size)) or [""]:
            if y < 80:
                doc.advance()
                doc.colour("#106956" if size == 18 else "#101525")
                y = 752
            doc.text(78, y, row)
            y -= size + 3
        y -= 6
    return doc.finish()


def render(d):
    flow = [
        line(d["agency"], "Heading1"),
        line(f"{d['kind']} #{d['id']:06}   /   {d['created'][:10]}", "Heading2"),
        line("Prepared for " + d["name"], "Heading3"),
        ("", 18),
    ]
    flow.extend(line(s) if s else ("", 10) for s in d["body"].splitlines())
    if d["kind"] != "Outreach":
        flow.append(
            line("Total    R {:,}.{:02}".format(*divmod(d["cents"], 100)), "Heading2")
        )
        if d["kind"] != "Invoice":
            flow.extend(
                [
                    ("", 30),
                    line(
                        "Accepted by ________________________     Date __________________"
                    ),
                ]
            )
    return compose(flow)


def intelligence_pdf(a):
    flow = [
        line("Khoding Technologies · Intelligence", "Heading1"),
        line(a["name"], "Heading2"),
        line(f"Audit {a['id']} · {a['created']} UTC · {a['state']}"),
        line(a["url"]),
        line(
            "Limited sample only. No compliance, conversion or revenue prediction. Offline layout excludes external assets."
        ),
    ]
    for group, m in a["scores"].items():
        flow.append(
            line(
                f"{group} · score {m['score'] if m['score'] is not None else 'unknown'} · coverage {m['coverage']} · confidence {m['confidence']}"
            )
        )
    for f in a["findings"]:
        flow.extend(
            [
                line(f"#{f['id']} {f['title']} · {f['state']}", "Heading3"),
                line(f"{f['method']} · {f['observed']} · {f['source']}"),
                line(f["description"]),
                line(f["excerpt"]),
                line(
                    f"Observed {f['value']} · expected {f['expected']} · confidence {f['confidence']} · severity {f['severity']}"
                ),
                line(f["action"]),
            ]
        )
        if o := f.get("opportunity"):
            price = (
                "Unpriced"
                if o["cents"] is None
                else "R {}.{:02}".format(*divmod(o["cents"], 100))
            )
            flow.extend(
                [
                    line(
                        f"{o['service']} · {o['priority']} · "
                        + ("Approved" if o["approved"] else "Pending approval"),
                        "Heading3",
                    ),
                    line(o["relevance"]),
                    line(
                        f"{o['deliverables']} · estimated {o['effort']} · indicative {price}"
                    ),
                ]
            )
    return compose(flow)
