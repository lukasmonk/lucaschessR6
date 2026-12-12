# Lucas Chess (R6) — Personalized Training Fork

This repository is a customized fork of [Lucas Chess R6](https://github.com/lukasmonk/lucaschessR6), anchored to official release **R6.2.4** (commit `9b1c1d073423f67e5f99c439918913d4f32caa5c`).

Its purpose is to build a personalized chess training environment focused on:

- Opening preparation (KIA, KID, Pirc)
- Positional understanding and piece coordination
- Defensive awareness and king safety
- Confirmed serious tactical blunder prevention

## Current Customization

- **Serious Blunder Confirmation Mode (`Stop only on confirmed serious blunders`)**:
  An opt-in mode under **Play -> Play against an engine -> Help configuration -> Play as long as you make no mistakes**.
  - Preserves the original Lucas Chess "Play as long as you make no mistakes" behavior when disabled (and for all legacy profiles).
  - Evaluates per-move loss from the mover's perspective without accumulating losses across turns.
  - Uses the fast Tutor as a preliminary filter (`Aviso cp` default `200`, `Validar cp` default `300`) and runs an independent Stockfish 19 confirmation search only for serious candidates.
  - Stops only on confirmed serious blunders (avoidable mate, decisive material loss, decisive attack, or confirmed tactical swing) and logs decisions to `UserData/serious-blunders.jsonl`.

## Project Documentation

- [AGENTS.md](AGENTS.md) — Contributor and AI coding agent guidelines
- [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) — Pedagogical scope, functional requirements, and acceptance criteria
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Code structure, decision pipeline, and design notes
- [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) — Branching model, macOS dev setup, and data isolation rules
- [docs/WINDOWS_BUILD.md](docs/WINDOWS_BUILD.md) — Windows setup, execution, and reversible `UserData` migration procedure
- [docs/TESTING.md](docs/TESTING.md) — Automated tests, regression results, and macOS vs. Windows validation status

---

## Upstream Project Information

Lucas Chess (R6) is a chess GUI originally created by Lucas Monge:

1. Train in many different ways.
2. Play chess against any UCI engine.
3. Compete against engines to obtain an Elo rating.
4. Utilities to edit games, create Polyglot books, run engine tournaments, and more.

### Dependencies

- Python 3.12+
- PySide6 (`6.8.3`)
- `python-chess`, `Cython`, `pillow`, `psutil`, `polib`, `sortedcontainers`, `requests`, `urllib3`, `charset-normalizer`, `idna`, `certifi`, `beautifulsoup4`

### Cloning & Git LFS

Upstream uses **Git LFS** for `*.nnue` files. Ensure Git LFS is installed before cloning on machines that pull LFS-tracked assets:

```bash
git lfs install
git clone <your-fork-url>
```

### Upstream Links

- Official repository: [https://github.com/lukasmonk/lucaschessR6](https://github.com/lukasmonk/lucaschessR6)
- Website: [https://lucaschess.pythonanywhere.com/](https://lucaschess.pythonanywhere.com/)
- Blog: [https://lucaschess.blogspot.com.es/](https://lucaschess.blogspot.com.es/)

### License & Attribution

This program is free software; you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation; either version 2 of the License, or (at your option) any later version.

This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.

See [LICENSE](LICENSE) for full license text and upstream attributions.
