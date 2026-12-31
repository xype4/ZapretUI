import os

CATEGORIES = ("General", "General Fake", "General Simple")


def categorize(name):
    n = name.lower()
    if "simple fake" in n:
        return "General Simple"
    if "fake" in n:
        return "General Fake"
    return "General"


class StrategyRepository:
    """Поиск и группировка стратегий general*.bat в папке Zapret."""

    def __init__(self, zapret_dir):
        self.zapret_dir = zapret_dir

    def find_bats(self):
        if not os.path.isdir(self.zapret_dir):
            return []
        return sorted(
            f for f in os.listdir(self.zapret_dir)
            if f.lower().startswith("general") and f.lower().endswith(".bat")
        )

    def group_bats(self, bat_files=None):
        if bat_files is None:
            bat_files = self.find_bats()
        groups = {category: [] for category in CATEGORIES}
        for name in bat_files:
            groups[categorize(name)].append(name)
        return groups

    def path(self, name):
        return os.path.join(self.zapret_dir, name)

    def exists(self, name):
        return os.path.isfile(self.path(name))
