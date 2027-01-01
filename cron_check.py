"""Cron expression validation and GitHub Actions scheduling hints."""
FIELD_RANGES = [(0, 59), (0, 23), (1, 31), (1, 12), (0, 7)]


def _element_in_range(value, low, high):
    return low <= value <= high


def _valid_field(field, low, high):
    if not field:
        return False
    for element in field.split(","):
        base = element.split("/")[0]
        if base == "*" or base.endswith("*"):
            base = base.rstrip("*")
        if base == "":
            continue
        if "-" in base:
            parts = base.split("-")
            if len(parts) != 2 or not all(p.isdigit() for p in parts):
                return False
            if not (_element_in_range(int(parts[0]), low, high) and
                    _element_in_range(int(parts[1]), low, high)):
                return False
            continue
        if not base.isdigit():
            return False
        if not _element_in_range(int(base), low, high):
            return False
    return True


def valid_cron(expression):
    """A minimal-but-strict validator for 5-field cron expressions."""
    if not expression or len(expression.split()) != 5:
        return False
    fields = expression.split()
    for index, field in enumerate(fields):
        low, high = FIELD_RANGES[index]
        if not _valid_field(field, low, high):
            return False
    return True


def schedule_issues(expression):
    """GitHub Actions schedules at exact hour boundaries are often delayed."""
    if not valid_cron(expression):
        return ["invalid cron expression"]
    minutes = expression.split()[0]
    minute_hit = any(m.isdigit() and int(m) == 0 for m in minutes.split(","))
    if minute_hit:
        return ["cron runs at the top-of-hour; GitHub Actions may delay it — offset the minute"]
    return []


if __name__ == "__main__":
    print(valid_cron("17 1 * * *"), schedule_issues("17 1 * * *"))
