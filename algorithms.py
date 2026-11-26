"""All the algorithms of the project, written by hand.

Every sorting/searching function returns the answer AND the number of
comparisons it made. Counting comparisons lets us measure the time
complexity T(n) as "number of steps", not only seconds (seconds change
from one computer to another, the number of steps does not).

    Sorting     : bubble_sort, merge_sort (Divide and Conquer)
    Searching   : linear_search, binary_search (Divide and Conquer), and the prefix versions
    Greedy      : greedy_schedule (activity selection), knapsack_greedy
    Dynamic Pr. : knapsack_dp
    Exhaustive  : knapsack_exhaustive
"""

EXHAUSTIVE_LIMIT = 16     # 2^16 = 65,536 combinations is still fast; 2^30 would take hours


def same(x):
    """Default 'key' function: sort/search by the item itself."""
    return x


# ---------------------------------------------------------------- SORTING

def bubble_sort(items, key=same):
    """Compare neighbours and swap them if they are in the wrong order. Repeat.

    Best case  : O(n)    (already sorted: one pass with no swap, then we stop)
    Average    : O(n^2)
    Worst case : O(n^2)  (reverse order)
    Extra space: O(1)    (only a few variables; it works on one copy of the list)
    """
    data = list(items)                 # work on a copy so the caller's list is not changed
    comparisons = 0
    n = len(data)
    for i in range(n - 1):
        swapped = False
        for j in range(n - 1 - i):     # the last i items are already in place
            comparisons += 1
            if key(data[j]) > key(data[j + 1]):
                data[j], data[j + 1] = data[j + 1], data[j]
                swapped = True
        if not swapped:                # a full pass without any swap = sorted, stop early
            break
    return data, comparisons


def merge(left, right, key=same):
    """Combine two SORTED lists into one sorted list."""
    result = []
    i = 0
    j = 0
    comparisons = 0
    while i < len(left) and j < len(right):
        comparisons += 1
        if key(left[i]) <= key(right[j]):      # <= keeps equal items in their original order
            result.append(left[i])
            i += 1
        else:
            result.append(right[j])
            j += 1
    while i < len(left):                       # copy what is left in `left`
        result.append(left[i])
        i += 1
    while j < len(right):                      # copy what is left in `right`
        result.append(right[j])
        j += 1
    return result, comparisons


def merge_sort(items, key=same):
    """Divide and Conquer sorting.

    Divide  : split the list into two halves
    Conquer : sort each half (the same function calls itself)
    Combine : merge the two sorted halves

    Time        : O(n log n) in the best, average and worst case
    Extra space : O(n) (the new lists created while merging)
    """
    if len(items) <= 1:
        return list(items), 0
    middle = len(items) // 2
    left, comparisons_left = merge_sort(items[:middle], key)
    right, comparisons_right = merge_sort(items[middle:], key)
    merged, comparisons_merge = merge(left, right, key)
    return merged, comparisons_left + comparisons_right + comparisons_merge


def insert_sorted(items, new_item, key=same):
    """Insert new_item into a list that is already sorted, so it stays sorted.

    Binary search finds the right position, then list.insert puts the item there.
    """
    low = 0
    high = len(items)
    while low < high:
        middle = (low + high) // 2
        if key(items[middle]) < key(new_item):
            low = middle + 1
        else:
            high = middle
    items.insert(low, new_item)


# -------------------------------------------------------------- SEARCHING

def linear_search(items, target, key=same):
    """Check the items one by one from the start. Works on any list.

    Best O(1) (first item) | Average O(n) | Worst O(n) (last item or not found)
    Returns (index, comparisons). The index is -1 when the target is not found.
    """
    comparisons = 0
    for index in range(len(items)):
        comparisons += 1
        if key(items[index]) == target:
            return index, comparisons
    return -1, comparisons


def binary_search(items, target, key=same):
    """Divide and Conquer searching. The list MUST be sorted.

    Look at the middle item. If the target is smaller, throw away the right half;
    if it is bigger, throw away the left half. Repeat with the half that is left.

    Best O(1) | Average O(log n) | Worst O(log n)
    Returns (index, comparisons). The index is -1 when the target is not found.
    """
    low = 0
    high = len(items) - 1
    comparisons = 0
    while low <= high:
        middle = (low + high) // 2
        comparisons += 1
        value = key(items[middle])
        if value == target:
            return middle, comparisons
        elif value < target:
            low = middle + 1
        else:
            high = middle - 1
    return -1, comparisons


def linear_prefix_search(items, prefix, key=same):
    """Find every item whose key starts with prefix, by checking ALL items. O(n)."""
    matches = []
    comparisons = 0
    for item in items:
        comparisons += 1
        if key(item).startswith(prefix):
            matches.append(item)
    return matches, comparisons


def binary_prefix_search(items, prefix, key=same):
    """Same answer as linear_prefix_search, but the list MUST be sorted by key.

    Step 1: binary search for the first item that is >= prefix.     O(log n)
    Step 2: walk forward while the items still start with prefix.   O(k) for k matches
    """
    low = 0
    high = len(items)
    comparisons = 0
    while low < high:
        middle = (low + high) // 2
        comparisons += 1
        if key(items[middle]) < prefix:
            low = middle + 1
        else:
            high = middle

    matches = []
    index = low
    while index < len(items):
        comparisons += 1
        if not key(items[index]).startswith(prefix):
            break
        matches.append(items[index])
        index += 1
    return matches, comparisons


# ----------------------------------------------- GREEDY: HOME VISIT SCHEDULE

def end_time(request):
    return request["end"]


def greedy_schedule(requests):
    """Activity selection with the Earliest Finish Time strategy (Greedy).

    One team can visit only one patient at a time. We want the MOST visits
    without overlapping times.

    1. Sort the requests by their end time (Merge Sort).
    2. Take the first one.
    3. Take the next request that STARTS at or after the end of the last chosen one.
    4. Repeat until no request is left.

    Each request is a dict with "start" and "end" (minutes after midnight).
    Returns (chosen, skipped). skipped is a list of (request, blocking_request).
    """
    ordered, _ = merge_sort(requests, key=end_time)
    chosen = []
    skipped = []
    last_end = 0
    for request in ordered:
        if request["start"] >= last_end:
            chosen.append(request)
            last_end = request["end"]
        else:
            skipped.append((request, chosen[-1]))      # it overlaps with the last chosen visit
    return chosen, skipped


# ------------------------- BENEFITS BUDGET (0/1 KNAPSACK, three strategies)
# Each request is a dict with "cost" (pesos) and "points" (priority 1 to 10).
# Goal: choose requests so the total cost is NOT more than the budget and the
# total points are as high as possible. A request is taken whole or not at all.

def make_result(chosen, steps):
    total_cost = 0
    total_points = 0
    for request in chosen:
        total_cost += request["cost"]
        total_points += request["points"]
    return {"chosen": chosen, "cost": total_cost, "points": total_points, "steps": steps}


def ratio_key(request):
    """Greedy rule: the best 'points per peso' goes first (negative so the biggest sorts first)."""
    return -request["points"] / request["cost"]


def knapsack_greedy(items, budget):
    """GREEDY: sort by points per peso, then take every request that still fits.

    Very fast, O(n log n), but NOT always the best answer. The "best choice now"
    can block a better combination later.
    """
    ordered, comparisons = merge_sort(items, key=ratio_key)
    steps = comparisons
    chosen = []
    spent = 0
    for request in ordered:
        steps += 1
        if spent + request["cost"] <= budget:
            chosen.append(request)
            spent += request["cost"]
    return make_result(chosen, steps)


def knapsack_dp(items, budget, unit=50):
    """DYNAMIC PROGRAMMING: always finds the best answer.

    table[i][w] = the most points we can get using only the first i requests
                  with a budget of w units (1 unit = `unit` pesos).

    Each cell is built from cells we already solved (overlapping subproblems):
        skip request i : table[i-1][w]
        take request i : table[i-1][w - cost] + points      (only if it fits)
    and we keep the bigger one.

    Time O(n x W) and space O(n x W), where W = budget / unit.
    """
    for request in items:
        if request["cost"] % unit != 0:
            raise ValueError("Every cost must be a multiple of " + str(unit) + " pesos")
    n = len(items)
    capacity = budget // unit
    costs = [request["cost"] // unit for request in items]
    points = [request["points"] for request in items]

    table = []
    for i in range(n + 1):
        table.append([0] * (capacity + 1))

    steps = 0
    for i in range(1, n + 1):
        for w in range(capacity + 1):
            steps += 1
            best = table[i - 1][w]                          # option 1: skip request i
            if costs[i - 1] <= w:                           # option 2: take request i
                take = table[i - 1][w - costs[i - 1]] + points[i - 1]
                if take > best:
                    best = take
            table[i][w] = best

    # Walk backwards through the table to find WHICH requests were taken.
    chosen = []
    w = capacity
    for i in range(n, 0, -1):
        if table[i][w] != table[i - 1][w]:                  # the value changed, so request i was taken
            chosen.append(items[i - 1])
            w -= costs[i - 1]
    chosen.reverse()
    return make_result(chosen, steps)


def knapsack_exhaustive(items, budget):
    """EXHAUSTIVE SEARCH (brute force): try every possible combination.

    n requests have 2^n combinations. Each number from 0 to 2^n - 1 is one
    combination: if bit i of the number is 1, request i is taken.
    Always correct, but the time grows like O(2^n x n), so only small n is allowed.
    """
    n = len(items)
    if n > EXHAUSTIVE_LIMIT:
        raise ValueError("Exhaustive search is only allowed for " + str(EXHAUSTIVE_LIMIT)
                         + " requests or fewer (there are 2^n combinations).")
    best_points = -1
    best_choice = []
    steps = 0
    for number in range(2 ** n):
        chosen = []
        cost = 0
        points = 0
        for i in range(n):
            steps += 1
            if (number >> i) & 1:                           # is bit i of the number equal to 1?
                chosen.append(items[i])
                cost += items[i]["cost"]
                points += items[i]["points"]
        if cost <= budget and points > best_points:
            best_points = points
            best_choice = chosen
    return make_result(best_choice, steps)
