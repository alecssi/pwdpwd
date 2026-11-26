"""Data structures written by hand (no libraries).

    LinkedList : visit history of each patient (newest visit first)
    MinHeap    : the priority queue (waiting line)
    Stack      : "Undo delete patient"
"""


class Node:
    """One box of a linked list: it holds data and points to the next box."""

    def __init__(self, data):
        self.data = data
        self.next = None


class LinkedList:
    """Singly linked list. New items are added at the front, so the newest comes first."""

    def __init__(self):
        self.head = None
        self.size = 0

    def __len__(self):
        return self.size

    def add_first(self, data):
        """Insert at the front. Takes the same time no matter how long the list is: O(1)."""
        node = Node(data)
        node.next = self.head
        self.head = node
        self.size += 1

    def to_list(self):
        """Traversal: walk from the head to the end and collect the items. O(n)."""
        items = []
        current = self.head
        while current is not None:
            items.append(current.data)
            current = current.next
        return items


class MinHeap:
    """Priority queue. The smallest item is always at index 0 (the top).

    Items are tuples like (tier, arrival_number, patient_id). Python compares
    tuples one value at a time, so a lower tier comes out first, and when the
    tier is the same, the earlier arrival comes out first.

    For the item at index i:  parent = (i - 1) // 2,  children = 2*i + 1 and 2*i + 2
    """

    def __init__(self):
        self.items = []

    def __len__(self):
        return len(self.items)

    def is_empty(self):
        return len(self.items) == 0

    def push(self, item):
        """Add an item at the end, then move it up until the heap rule is true. O(log n)."""
        self.items.append(item)
        self._move_up(len(self.items) - 1)

    def pop(self):
        """Remove and return the smallest item. O(log n)."""
        if self.is_empty():
            raise IndexError("The queue is empty")
        top = self.items[0]
        last = self.items.pop()          # take the last item out...
        if self.items:                   # ...and put it at the top, then move it down
            self.items[0] = last
            self._move_down(0)
        return top

    def peek(self):
        """Look at the smallest item without removing it. O(1)."""
        if self.is_empty():
            raise IndexError("The queue is empty")
        return self.items[0]

    def remove(self, item):
        """Remove one specific item (for example a patient who cancels).

        Simple approach: keep everything except that item, then build the heap again.
        Returns True if the item was found. O(n log n).
        """
        if item not in self.items:
            return False
        remaining = [other for other in self.items if other != item]
        self.items = []
        for other in remaining:
            self.push(other)
        return True

    def _move_up(self, i):
        while i > 0:
            parent = (i - 1) // 2
            if self.items[i] < self.items[parent]:
                self.items[i], self.items[parent] = self.items[parent], self.items[i]
                i = parent
            else:
                break

    def _move_down(self, i):
        size = len(self.items)
        while True:
            left = 2 * i + 1
            right = 2 * i + 2
            smallest = i
            if left < size and self.items[left] < self.items[smallest]:
                smallest = left
            if right < size and self.items[right] < self.items[smallest]:
                smallest = right
            if smallest == i:
                break
            self.items[i], self.items[smallest] = self.items[smallest], self.items[i]
            i = smallest


class Stack:
    """Last in, first out. Push adds on top, pop removes the top."""

    def __init__(self):
        self.items = []

    def __len__(self):
        return len(self.items)

    def is_empty(self):
        return len(self.items) == 0

    def push(self, item):
        self.items.append(item)

    def pop(self):
        if self.is_empty():
            raise IndexError("Nothing to undo")
        return self.items.pop()

    def peek(self):
        if self.is_empty():
            raise IndexError("Nothing to undo")
        return self.items[-1]
