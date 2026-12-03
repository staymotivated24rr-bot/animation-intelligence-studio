"""Narration-grounded process models shared by planning and verification."""

import re
from dataclasses import dataclass


BARRIER = re.compile(r"\b(membranes?|filters?|sieves?|pores?|mesh|screens?)\b", re.I)
PARTICLE = r"\s+(?:dissolved\s+)?(?:particles?|molecules?|ions?|grains?|solutes?|beads?)\b"
SMALL = r"\b(?:small(?:er)?|tiny)" + PARTICLE
LARGE = r"\b(?:large(?:r)?|big(?:ger)?|oversized)" + PARTICLE
CROSS = r"\b(?:pass(?:es)?|fit(?:s)?|cross(?:es)?|slip(?:s)?)\b"
STOP = r"\b(?:block\w*|stop\w*|stay\w*|remain\w*|too\s+(?:wide|large|big)|cannot|can't|won't)\b"
PASS = re.compile(SMALL + r".{0,72}?" + CROSS, re.I)
BLOCK = re.compile(LARGE + r".{0,72}?" + STOP, re.I)
REVERSE_PASS = re.compile(LARGE + r".{0,72}?" + CROSS, re.I)
REVERSE_BLOCK = re.compile(SMALL + r".{0,72}?" + STOP, re.I)
NEGATED = re.compile(r"\b(no|not|never|cannot|can't|doesn't|don't|won't)\b", re.I)
CLAUSES = re.compile(r"[.!?;,]|\b(?:while|whereas|but)\b", re.I)
FILTER_PHASES = {"setup": "Compare particles and pores", "pass": "Smaller particles pass",
                 "block": "Larger particles stay behind", "separate": "Size separates the mixture"}
PORE_RADIUS = .048
SMALL_RADIUS = .026
LARGE_RADIUS = .073
BARRIER_HALF_WIDTH = .025


@dataclass(frozen=True)
class ProcessBeat:
    phase: str
    evidence: tuple[str, ...]
    small_crossed: bool
    large_stopped: bool


def passing_evidence(text):
    small = PASS.search(text)
    return small if small and not NEGATED.search(small.group()) else None


def filter_narrative(chunks):
    document = "".join(chunks)
    clauses = CLAUSES.split(document)
    if not (BARRIER.search(document) and any(map(passing_evidence, clauses)) and any(map(BLOCK.search, clauses))):
        return None
    for clause in clauses:
        reverse = REVERSE_PASS.search(clause)
        if (reverse and not NEGATED.search(reverse.group())) or REVERSE_BLOCK.search(clause):
            raise ValueError("The script gives conflicting size-filter instructions. Clarify which particles can pass.")
    phases = []
    passed = blocked = False
    for index, chunk in enumerate(chunks, 1):
        beat_clauses = CLAUSES.split(chunk)
        small = next(filter(None, map(passing_evidence, beat_clauses)), None)
        large = next(filter(None, map(BLOCK.search, beat_clauses)), None)
        barrier = BARRIER.search(chunk)
        evidence = tuple(match.group() for match in (small, large, barrier) if match)
        if small or large:
            phase = "separate" if small and large else "pass" if small else "block"
        elif barrier:
            phase = "separate" if passed and blocked else "setup"
        elif passed and blocked and re.search(r"\b(size|separat\w*|result|mixture|sides)\b", chunk, re.I):
            phase = "separate"
        else:
            raise ValueError(f"Local planning could not ground size filtering in narration beat {index}. "
                             "Name the particles or barrier in that beat, supply a storyboard, or choose a planning provider.")
        phases.append(ProcessBeat(phase, evidence, passed, blocked))
        passed |= small is not None
        blocked |= large is not None
    return phases


def filter_positions(phase, time, small_crossed=False, large_stopped=False):
    """Horizontal cross-section in units of the composition width."""
    u = max(0, min(1, time))
    progress = u * u * (3 - 2 * u)
    small = -.37 + (.70 * progress if phase in {"pass", "separate"} else 0)
    if small_crossed:
        small = .33
    stop = -BARRIER_HALF_WIDTH - LARGE_RADIUS
    approach = min(1, u / .74)
    large = -.29 + (stop + .29) * approach * approach * (3 - 2 * approach)
    if large_stopped:
        large = stop
    elif phase not in {"block", "separate"}:
        large = -.29
    return small, large
