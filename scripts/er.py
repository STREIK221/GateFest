from pathlib import Path

from backend.db import metadata

lines = [
    'digraph ER {graph[rankdir=LR,nodesep=.18,ranksep=.6];node[shape=record,fontname="Arial",fontsize=12,color="#4935bb"];edge[fontsize=10];'
]
for t in metadata.sorted_tables:
    fields = []
    for c in t.columns:
        label = (
            ("PK " if c.primary_key else "FK " if c.foreign_keys else "")
            + c.name
            + (" ?" if c.nullable else "")
        )
        fields.append(label)
        for fk in c.foreign_keys:
            left = "0..1" if c.nullable else "1"
            right = "0..1" if t.name == "slots" and c.name == "event_id" else "0..*"
            lines.append(
                f'{fk.column.table.name}->{t.name} [dir=none,taillabel="{left}",headlabel="{right}",labeldistance=1.6];'
            )
    lines.append(t.name + ' [label="{' + t.name + "|" + r"\l".join(fields) + r'\l}"];')
Path("docs/diagrams/er.dot").write_text("\n".join(lines + ["}"]))
