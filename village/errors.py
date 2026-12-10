"""Errors that name what is wrong. Every refusal in the village lists all its reasons at once."""


class VillageError(Exception):
    def __init__(self, problems):
        self.problems = list(problems) if not isinstance(problems, str) else [problems]
        super().__init__("\n".join(self.problems))


class ConfigError(VillageError):
    """The config file is missing, unreadable or breaks the schema."""


class SourceError(VillageError):
    """A task source could not be read, or returned rows that break the task contract."""


class BuildError(VillageError):
    """The page cannot be built honestly (layout full, public text leaks, bad override...)."""
