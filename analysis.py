"""Algorithm analysis and comparison (the same problem solved by different algorithms).

For every test we give the SAME input to each algorithm and measure:
    - comparisons / steps  : T(n) counted as steps. This does not depend on the computer.
    - milliseconds         : the real running time. This depends on the computer.
    - peak memory (KB)     : the space used, measured with tracemalloc.

Run it without the website:   python analysis.py
"""
import random
import time
import tracemalloc

from algorithms import (binary_search, bubble_sort, knapsack_dp, knapsack_exhaustive,
                        knapsack_greedy, linear_search, merge_sort)

SORT_SIZE_CHOICES = {
    "small": [100, 500, 1000],
    "medium": [100, 1000, 2000],
    "large": [500, 2000, 5000],      # Bubble Sort needs several seconds here
}
SORT_CASES = [
    ("best", "Best case (already sorted)"),
    ("average", "Average case (random order)"),
    ("worst", "Worst case (reverse order)"),
]
SEARCH_SIZES = [1000, 10000, 100000]
LOOKUPS = 50                          # how many searches we average
STRATEGY_SIZES = [8, 12, 16]          # number of benefit requests
COSTS = [300, 400, 500, 1200, 3500]   # the same costs as the benefit list


# ----------------------------------------------------------- measuring

def timed(function, *arguments):
    """Run function(*arguments). Returns (its result, milliseconds)."""
    start = time.perf_counter()
    result = function(*arguments)
    milliseconds = (time.perf_counter() - start) * 1000
    return result, milliseconds


def peak_memory_kb(function, *arguments):
    """Run function(*arguments) and return the most memory it used at one time, in KB."""
    tracemalloc.start()
    function(*arguments)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return peak / 1024


# --------------------------------------------------------- test data

def make_numbers(n, case, seed=2024):
    """n random patient numbers, arranged for the best, average or worst case of sorting."""
    rng = random.Random(seed)                # same seed = same data every time
    numbers = [rng.randint(1, 1000000) for _ in range(n)]
    if case == "best":
        numbers.sort()
    elif case == "worst":
        numbers.sort(reverse=True)
    return numbers


def make_requests(n, seed=0):
    """n random benefit requests (cost in pesos, priority points 1 to 10)."""
    rng = random.Random(seed + n)
    return [{"cost": rng.choice(COSTS), "points": rng.randint(1, 10)} for _ in range(n)]


def half_of_total_cost(requests):
    total = sum(request["cost"] for request in requests)
    return max(50, total // 2 // 50 * 50)


# --------------------------------------------------------- the tests

def run_sort_test(sizes):
    """Bubble Sort vs Merge Sort on the same data."""
    rows = []
    memory = []
    for n in sizes:
        for case, label in SORT_CASES:
            numbers = make_numbers(n, case)
            (bubble_result, bubble_steps), bubble_ms = timed(bubble_sort, numbers)
            (merge_result, merge_steps), merge_ms = timed(merge_sort, numbers)
            if bubble_ms < merge_ms:
                faster, ratio = "Bubble Sort", merge_ms / max(bubble_ms, 0.000001)
            else:
                faster, ratio = "Merge Sort", bubble_ms / max(merge_ms, 0.000001)
            rows.append({"size": n, "case": label, "bubble_steps": bubble_steps, "bubble_ms": bubble_ms,
                         "merge_steps": merge_steps, "merge_ms": merge_ms, "faster": faster,
                         "ratio": ratio, "same_answer": bubble_result == merge_result == sorted(numbers)})
        # Memory does not depend on the order of the data, so we use sorted data
        # (it keeps Bubble Sort fast while we measure).
        numbers = make_numbers(n, "best")
        memory.append({"size": n, "bubble_kb": peak_memory_kb(bubble_sort, numbers),
                       "merge_kb": peak_memory_kb(merge_sort, numbers)})
    return {"rows": rows, "memory": memory}


def measure_lookups(search_function, numbers, targets):
    """Average comparisons and average microseconds for one search."""
    total_comparisons = 0
    start = time.perf_counter()
    for target in targets:
        index, comparisons = search_function(numbers, target)
        total_comparisons += comparisons
    seconds = time.perf_counter() - start
    return total_comparisons / len(targets), seconds / len(targets) * 1000000


def run_search_test(sizes=None):
    """Linear Search vs Binary Search on the same sorted list."""
    sizes = sizes or SEARCH_SIZES
    rows = []
    for n in sizes:
        rng = random.Random(7)
        numbers = sorted(rng.sample(range(1, n * 10), n))
        found = [rng.choice(numbers) for _ in range(LOOKUPS)]
        missing = [-1] * LOOKUPS                 # smaller than everything: Linear must check all n items
        for label, targets in (("Average case (the patient is in the list)", found),
                               ("Worst case (the patient is not in the list)", missing)):
            linear_steps, linear_us = measure_lookups(linear_search, numbers, targets)
            binary_steps, binary_us = measure_lookups(binary_search, numbers, targets)
            rows.append({"size": n, "case": label, "linear_steps": linear_steps, "linear_us": linear_us,
                         "binary_steps": binary_steps, "binary_us": binary_us,
                         "ratio": linear_us / max(binary_us, 0.000001)})
    return {"rows": rows}


def run_strategy_test(sizes=None):
    """Greedy vs Dynamic Programming vs Exhaustive Search on the same benefit requests."""
    sizes = sizes or STRATEGY_SIZES
    rows = []
    for n in sizes:
        requests = make_requests(n)
        budget = half_of_total_cost(requests)
        greedy, greedy_ms = timed(knapsack_greedy, requests, budget)
        dp, dp_ms = timed(knapsack_dp, requests, budget)
        exhaustive, exhaustive_ms = timed(knapsack_exhaustive, requests, budget)
        rows.append({
            "size": n, "budget": budget,
            "greedy": greedy, "greedy_ms": greedy_ms, "greedy_kb": peak_memory_kb(knapsack_greedy, requests, budget),
            "dp": dp, "dp_ms": dp_ms, "dp_kb": peak_memory_kb(knapsack_dp, requests, budget),
            "exhaustive": exhaustive, "exhaustive_ms": exhaustive_ms,
            "exhaustive_kb": peak_memory_kb(knapsack_exhaustive, requests, budget),
            "greedy_is_best": greedy["points"] == dp["points"],
            "dp_matches_exhaustive": dp["points"] == exhaustive["points"],
        })
    return {"rows": rows, "classic": run_classic_example()}


def run_classic_example():
    """A small case where Greedy gives a worse answer than the other two."""
    requests = [{"name": "Cane", "cost": 500, "points": 60},
                {"name": "Walker", "cost": 1000, "points": 100},
                {"name": "Wheelchair", "cost": 1500, "points": 120}]
    budget = 2500
    results = []
    for name, function in (("Greedy", knapsack_greedy), ("Dynamic Programming", knapsack_dp),
                           ("Exhaustive Search", knapsack_exhaustive)):
        result = function(requests, budget)
        results.append({"method": name, "names": [r["name"] for r in result["chosen"]],
                        "cost": result["cost"], "points": result["points"]})
    return {"requests": requests, "budget": budget, "results": results}


# --------------------------------------------------- print in the terminal

def main():
    print("SORTING: Bubble Sort vs Merge Sort")
    result = run_sort_test(SORT_SIZE_CHOICES["medium"])
    for row in result["rows"]:
        print("  n=%-5d %-30s bubble %9d steps %9.2f ms | merge %7d steps %8.2f ms | %s" % (
            row["size"], row["case"], row["bubble_steps"], row["bubble_ms"],
            row["merge_steps"], row["merge_ms"], row["faster"]))
    print("\nSEARCHING: Linear Search vs Binary Search (average of %d lookups)" % LOOKUPS)
    for row in run_search_test()["rows"]:
        print("  n=%-7d %-44s linear %9.1f steps %8.1f us | binary %5.1f steps %6.1f us" % (
            row["size"], row["case"], row["linear_steps"], row["linear_us"],
            row["binary_steps"], row["binary_us"]))
    print("\nBENEFITS: Greedy vs Dynamic Programming vs Exhaustive Search")
    for row in run_strategy_test()["rows"]:
        print("  n=%-3d greedy %3d pts %8d steps | dp %3d pts %8d steps | exhaustive %3d pts %9d steps %8.1f ms" % (
            row["size"], row["greedy"]["points"], row["greedy"]["steps"], row["dp"]["points"],
            row["dp"]["steps"], row["exhaustive"]["points"], row["exhaustive"]["steps"],
            row["exhaustive_ms"]))


if __name__ == "__main__":
    main()
