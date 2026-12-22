# Mathematical Model

## Problem definition

Let each unfinished, catalog-backed study-plan placement be an item $i \in I$. Let future semesters in the planning horizon be $t \in T = \{1, \ldots, H\}$. A placement is one required position in a student's plan. This distinction allows a course such as Graduation Project to appear in two separate semesters.

### Input data

- $c_i$: credit hours for placement $i$.
- $o_{it}$: one when the study-plan semester pattern allows placement $i$ in future term $t$, and zero otherwise.
- $C$: maximum credit hours allowed in any planned term.
- $P$: prerequisite pairs $(j, i)$, where placement $j$ must be completed before placement $i$.
- $Q$: corequisite pairs $(i, j)$, where both placements must be taken in the same term.
- $R \subseteq I$: unfinished placements whose latest recorded attempt failed.

Passed courses and current enrollments are removed from $I$. Current enrollments are assumed to be passed before the first planned term. For duplicate catalog courses represented by multiple plan placements, the model treats each placement as a separate requirement and enforces their source-plan order.

## Decision variables

$$
x_{it} = \begin{cases}
1 & \text{if placement } i \text{ is assigned to term } t \\
0 & \text{otherwise}
\end{cases}
$$

$$
s_i \in \{1, \ldots, H\} \quad \text{term assigned to placement } i
$$

$$
M \in \{1, \ldots, H\} \quad \text{last term used by the plan}
$$

## Constraints

### Assign every modeled requirement once

$$
\sum_{t \in T} x_{it} = 1 \qquad \forall i \in I
$$

$$
s_i = \sum_{t \in T} t x_{it} \qquad \forall i \in I
$$

### Respect the course offering pattern

$$
x_{it} \le o_{it} \qquad \forall i \in I,\; t \in T
$$

The pattern repeats first-semester and second-semester placements across future academic years. It is inferred from the study-plan source and must be checked against actual course offerings.

### Respect the credit limit

$$
\sum_{i \in I} c_i x_{it} \le C \qquad \forall t \in T
$$

### Complete prerequisites first

For each unsatisfied prerequisite pair $(j, i) \in P$:

$$
s_i \ge s_j + 1
$$

If the prerequisite is already passed or in progress, no future-term precedence constraint is needed. An unresolved source prerequisite is surfaced as a warning and is not represented as a fabricated course.

### Take corequisites together

For each matched corequisite pair $(i, j) \in Q$:

$$
s_i = s_j
$$

### Keep split plan placements in sequence

For consecutive unfinished placements $i$ and $j$ of the same catalog course, in source-plan order:

$$
s_j \ge s_i + 1
$$

### Track the last planned term

$$
M \ge s_i \qquad \forall i \in I
$$

The implementation uses a CP-SAT maximum constraint so $M$ equals the final term that contains a course.

## Objective

The solver uses a three-stage lexicographic objective. Each stage is solved before the next one, so a later preference cannot worsen an earlier objective.

### Stage 1: shortest completion time

$$
\min M
$$

### Stage 2: early failed-course retakes

After fixing the optimal value $M^*$, minimize the sum of future term numbers for outstanding failed courses:

$$
\min \sum_{i \in R} s_i
$$

### Stage 3: balanced credit loads

Let $L_t = \sum_{i \in I} c_i x_{it}$ be term $t$'s load, and let $W = \sum_{i \in I} c_i$ be all remaining credits. For each term up to $M^*$, use a nonnegative deviation variable $d_t$:

$$
d_t \ge M^* L_t - W
$$

$$
d_t \ge W - M^* L_t
$$

Then minimize total deviation:

$$
\min \sum_{t=1}^{M^*} d_t
$$

This is an integer linear absolute-deviation measure around the average remaining load. It does not add courses, exceed the credit limit, delay a failed-course retake, or increase the minimum completion time.

## Solver

The application builds the model in OR-Tools CP-SAT. It reports OPTIMAL when the solver proves every objective stage optimal. It reports FEASIBLE when it finds a valid schedule but reaches the configured time limit before proving the full optimum. Infeasible settings leave no displayed schedule and prompt the user to review the horizon, credit limit, or source constraints.
