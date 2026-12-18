from services.google_sheets import ATTENDANCE_HEADERS, push_rows, record_to_row


class FakeWS:
    def __init__(self, rows):
        self.rows = [list(map(str, r)) for r in rows]

    def get_all_values(self):
        return self.rows

    def batch_update(self, data, value_input_option=None):
        for item in data:
            n = int(item["range"].split(":")[0][1:])
            self.rows[n - 1] = [str(x) for x in item["values"][0]]

    def delete_rows(self, n):
        del self.rows[n - 1]

    def append_rows(self, rows, value_input_option=None):
        self.rows += [[str(x) for x in r] for r in rows]


def r(date="2026-12-01", tg=1, worked=11.0, deleted=0):
    return {"work_date": date, "telegram_id": tg, "username": None, "full_name": "Ali", "start_time": "08:00",
            "end_time": "20:00", "deduction": 1.0, "worked_hours": worked, "message_id": 5,
            "created_at": "2026-12-07 10:00:00", "deleted": deleted}


def test_append_update_delete():
    ws = FakeWS([ATTENDANCE_HEADERS, record_to_row(r()), record_to_row(r("2026-12-02"))])
    push_rows(ws, [r(worked=8.0), r("2026-12-03"), r("2026-12-02", deleted=1)])
    dates = [row[0] for row in ws.rows[1:]]
    assert dates == ["01.12.2026", "03.12.2026"]
    assert ws.rows[1][7] == "8.0"           # yangilandi, takroran qo'shilmadi


def test_same_date_other_user_is_separate_row():
    ws = FakeWS([ATTENDANCE_HEADERS, record_to_row(r(tg=1))])
    push_rows(ws, [r(tg=2, worked=4.0)])
    assert len(ws.rows) == 3
    assert ws.rows[1][1] == "1" and ws.rows[2][1] == "2"
