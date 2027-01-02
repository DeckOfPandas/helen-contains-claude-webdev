# Claude Code Rules for <PROJECT>

@.claude/kit/RULES.md

## This project
The rules above come from the kit and change only through `/kit-sync`. This
project's own rules go here. A rule that deliberately differs from the kit's
says so: "this project overrides the kit's <rule>: …".

- Kit tests: `sh scripts/pytest.sh tests/kit`. `python3 -m pytest` runs those
  and every test this project has under `tests/`.
- <Project build / test / serve commands go here.>
