"""What the owner reads while they try a feature."""

from collections.abc import Awaitable, Callable


class Report:
    """What the owner reads."""

    def __init__(self) -> None:
        self.wrong = 0
        self._steps = 0

    def step(self, title: str) -> None:
        self._steps += 1
        print(f"\n{self._steps}. {title}")

    def came_out(self, good: bool, words: str) -> None:
        self.wrong += not good
        print(f"   {' ok  ' if good else 'WRONG'} {words}")

    def say(self, words: str) -> None:
        print(f"         {words}")


type Step = Callable[[Report], Awaitable[None]]


async def run_all(steps: list[Step]) -> int:
    """How many things came out wrong. A step that breaks does not stop the next one."""
    report = Report()
    for step in steps:
        try:
            await step(report)
        except Exception as error:
            report.came_out(False, f"It broke: {type(error).__name__}: {error}".splitlines()[0])
    if report.wrong:
        print(f"\n{report.wrong} {'thing' if report.wrong == 1 else 'things'} came out wrong.")
    else:
        print("\nEverything came out as it should.")
    return report.wrong
