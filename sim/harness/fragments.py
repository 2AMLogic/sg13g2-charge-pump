"""Read a schematic assembled with relative, single-line .include cards."""

from pathlib import Path


def read_fragment(path: Path, substitutions: dict[Path, Path] | None = None) -> str:
    """Inline the same device cards for ngspice and the SOA inventory.

    A study can substitute a complete fragment (e.g. the phase generator).
    PDK libraries and analysis commands belong to the outer deck.
    """
    lines = []
    for line in path.read_text().splitlines(keepends=True):
        words = line.split()
        if words and words[0].lower() == ".include":
            if len(words) != 2:
                raise ValueError(f"{path}: expected one include path on {line.strip()!r}")
            child = path.parent / words[1]
            if substitutions:
                child = substitutions.get(child.resolve(), child)
            lines.append(read_fragment(child, substitutions))
        else:
            lines.append(line)
    return "".join(lines)
