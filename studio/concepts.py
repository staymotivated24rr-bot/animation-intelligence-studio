"""Deterministic educational traces and benchmark fixtures."""

CONCEPTS = {
    "backtracking": ("Backtracking search", ("backtrack", "depth first", "dfs"), 24),
    "merge-sort": ("Merge sort", ("merge sort", "mergesort"), 24),
    "morphology": ("Image erosion and dilation", ("erosion", "dilation", "morphology"), 24),
    "automata": ("NFA to DFA conversion", ("nfa", "automata", "subset construction"), 24),
    "sdlc": ("Software development life cycle", ("sdlc", "development life cycle", "development lifecycle"), 24),
    "binary-search": ("Binary search", ("binary search",), 24),
}

TREE = {
    "objects": [
        {"id": "A", "label": "A", "x": .50, "y": .24}, {"id": "B", "label": "B", "x": .24, "y": .53},
        {"id": "C", "label": "C", "x": .76, "y": .53}, {"id": "D", "label": "D", "x": .12, "y": .82},
        {"id": "G", "label": "Goal", "x": .88, "y": .82},
    ],
    "edges": [["A", "B"], ["A", "C"], ["B", "D"], ["C", "G"]],
}


def beat(title, caption, drawing):
    return {"title": title, "narration": caption, "diagram": drawing}


def backtracking():
    path = []
    neighbors = {}
    for source, target in TREE["edges"]:
        neighbors.setdefault(source, []).append(target)

    def visit(node):
        path.append(("choose", node))
        if node == "G":
            return True
        for child in neighbors.get(node, []):
            if visit(child):
                return True
        path.append(("undo", node))
        return False

    visit("A")
    messages = {
        ("choose", "A"): ("Start at the root", "Each path is a sequence of choices. Begin at A."),
        ("choose", "B"): ("Try one branch", "Choose B and remember A so you can return."),
        ("choose", "D"): ("Recognize a dead end", "D has no remaining choices and is not the goal."),
        ("undo", "D"): ("Undo the last choice", "Remove D from the path and move back to B."),
        ("undo", "B"): ("Back up again", "B has no untried children. Return to A and try C."),
        ("choose", "C"): ("Explore the alternative", "Choose C. This branch still has an option."),
        ("choose", "G"): ("Keep the successful path", "A, C, Goal. Remember the pattern: choose, test, undo."),
    }
    trace = []
    active = "A"
    stack = []
    for action, node in path:
        before = active
        if action == "choose":
            stack.append(node)
        else:
            assert stack.pop() == node
        active = stack[-1]
        title, caption = messages[action, node]
        trace.append(beat(title, caption, {
            **TREE, "kind": "graph", "focus": active, "previous": before,
            "path": stack.copy(), "dead": node == "D" or node == "B" and action == "undo",
        }))
    return trace


def merge_sort():
    values = [7, 2, 5, 1]
    left, right = sorted(values[:2]), sorted(values[2:])
    remaining = [left.copy(), right.copy()]
    output = []
    for _ in range(len(values)):
        if not remaining[0]:
            side = 1
        elif not remaining[1]:
            side = 0
        else:
            side = int(remaining[1][0] < remaining[0][0])
        output.append(remaining[side].pop(0))
    data = [
        ("Split the input", "Split the array in half until each part has only one number.", [values, values[:2], values[2:]]),
        ("Sort the small parts", "A one-element array is already sorted. Merge adjacent singletons in order.", [[7], [2], [5], [1]]),
        ("Compare front elements", "Compare the first unused elements of the two sorted halves.", [left, right]),
        ("Take the smaller element", "Take one first, then two. Each choice extends the sorted output.", [left, right, output[:2]]),
        ("Finish the merge", "Copy the remaining elements in order. Split, sort, then merge.", [left, right, output]),
    ]
    return [beat(title, caption, {"kind": "arrays", "arrays": arrays}) for title, caption, arrays in data]


def morphology():
    source = [[0, 0, 0, 0, 0], [0, 1, 1, 1, 0], [0, 1, 1, 1, 0], [0, 1, 1, 0, 0], [0, 0, 0, 0, 0]]
    kernel = [(0, 0), (-1, 0), (1, 0), (0, -1), (0, 1)]

    def apply(op):
        return [[int(op(source[y+dy][x+dx] if 0 <= y+dy < 5 and 0 <= x+dx < 5 else 0
                         for dy, dx in kernel)) for x in range(5)] for y in range(5)]

    return [
        beat("Start with a binary image", "Bright cells are foreground pixels. The cross probes five cells.",
             {"kind": "grids", "grids": [source], "labels": ["Input"], "kernel": True}),
        beat("Erosion requires every cell", "Keep a center pixel only when every cell under the cross is foreground.",
             {"kind": "grids", "grids": [source, apply(all)], "labels": ["Input", "Erosion"], "kernel": True}),
        beat("Dilation requires any cell", "Light the center when at least one cell under the cross is foreground.",
             {"kind": "grids", "grids": [source, apply(any)], "labels": ["Input", "Dilation"], "kernel": True}),
        beat("Compare the two operations", "Erosion shrinks foreground. Dilation grows it. Cells beyond the image count as zero.",
             {"kind": "grids", "grids": [apply(all), source, apply(any)], "labels": ["Erosion", "Input", "Dilation"]}),
    ]


def automata():
    transitions = {("q0", "0"): {"q0"}, ("q0", "1"): {"q0", "q1"},
                   ("q1", "0"): set(), ("q1", "1"): set()}
    start = frozenset({"q0"})
    states = [start]
    table = []
    for state in states:
        destinations = []
        for letter in "01":
            destination = frozenset().union(*(transitions[item, letter] for item in state))
            if destination not in states:
                states.append(destination)
            destinations.append(destination)
        table.append([state, *destinations])

    def label(state):
        return "{" + ", ".join(sorted(state)) + "}" + (" *" if "q1" in state else "")

    entries = [[label(item) for item in row] for row in table]
    return [
        beat("Track possible states", "An NFA can reach more than one state on the same input. Begin with q zero.",
             {"kind": "table", "headers": ["Subset", "Read 0", "Read 1"], "rows": entries[:1]}),
        beat("Build a state for each set", "From q zero on one, the possible states are q zero and q one together.",
             {"kind": "table", "headers": ["Subset", "Read 0", "Read 1"], "rows": entries}),
        beat("Mark accepting subsets", "Mark every subset containing q one as accepting. Both reachable rows have one result per input.",
             {"kind": "table", "headers": ["Subset", "Read 0", "Read 1"], "rows": entries}),
    ]


def sdlc():
    stages = ["Plan", "Design", "Build", "Test", "Release", "Maintain"]
    narration = [
        "Define the problem, users and success criteria before choosing a solution.",
        "Sketch how the system, data and interfaces will meet the requirements.",
        "Implement small slices and integrate them as you go.",
        "Check behavior with representative scenarios. Fix defects before release.",
        "Release a version and observe how it behaves in use.",
        "Maintenance turns observations into new requirements. The cycle can start again.",
    ]
    return [
        beat(stage, narration[index], {"kind": "cycle", "stages": stages, "selected": index})
        for index, stage in enumerate(stages)
    ]


def binary_search():
    values, target = [2, 4, 7, 9, 11, 15, 21], 11
    left, right, trace = 0, len(values)-1, []
    while left <= right:
        mid = (left + right)//2
        found = values[mid] == target
        trace.append(beat(
            "Found the target" if found else f"Compare {values[mid]} with {target}",
            f"The middle value is {values[mid]}. " + (
                "The search is complete." if found else "Keep only the half where the target can still be."
            ), {"kind": "arrays", "arrays": [values], "bounds": [left, mid, right]},
        ))
        if found:
            break
        if values[mid] < target:
            left = mid + 1
        else:
            right = mid - 1
    return trace


BUILDERS = {
    "backtracking": backtracking, "merge-sort": merge_sort, "morphology": morphology,
    "automata": automata, "sdlc": sdlc, "binary-search": binary_search,
}
