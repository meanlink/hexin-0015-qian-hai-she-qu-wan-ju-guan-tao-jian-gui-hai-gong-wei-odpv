from datetime import date


def seed_kits(conn):
    specs = (
        ("CATAPULT-09", "弹射力学盒", "构建并比较杠杆臂", {"lever": 2, "clip": 6}),
        ("MOSAIC-12", "立体拼贴盒", "多人拼接与配色", {"tile": 12, "base": 2, "guide": 1}),
        ("ORBIT-05", "磁轨拼搭盒", "搭建轨道与坡度", {"rail": 4, "ball": 3, "post": 4}),
    )
    for code, title, purpose, components in specs:
        conn.execute(
            "INSERT INTO play_kit(code,title,purpose) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
            (code, title, purpose),
        )
        for name, quantity in components.items():
            conn.execute(
                """
                INSERT INTO kit_manifest(kit_code,component,required)
                VALUES (%s,%s,%s) ON CONFLICT DO NOTHING
                """,
                (code, name, quantity),
            )

    for ref, code, member in (
        ("RET-755", "CATAPULT-09", "MEMBER-A28"),
        ("RET-756", "MOSAIC-12", "MEMBER-F15"),
        ("RET-757", "ORBIT-05", "MEMBER-D36"),
    ):
        conn.execute(
            """
            INSERT INTO kit_loan(ref,kit_code,member_code,due_on,state)
            VALUES (%s,%s,%s,%s,'out') ON CONFLICT DO NOTHING
            """,
            (ref, code, member, date(2026, 11, 25)),
        )
