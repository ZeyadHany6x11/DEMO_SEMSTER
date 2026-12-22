# From Course Confusion to a Clear Path

Every student reaches a point in the semester when the next step is less obvious than the last. A missed course can block a later subject. A failed attempt may need a place in the next plan. At the same time, the student has a limited number of credit hours they can reasonably carry.

That situation matters to SEMSTER because the assistant already brings together study plans, course prerequisites, and sample academic records. The information helps a student find facts, but turning those facts into a practical route across future semesters still takes careful manual work. When several requirements interact, one small scheduling decision can delay the rest of the degree.

## The idea

The project adds a study-plan optimizer to SEMSTER. A student or adviser chooses one of SEMSTER's synthetic example records, sets the first future semester, chooses a credit-hour limit, and asks the system to build a course roadmap. The Python application reads the English course details, plan placements, prerequisite links, and student course outcomes from SEMSTER's existing academic database.

Google OR-Tools CP-SAT searches for a feasible assignment of each unfinished catalog course to a future semester. The roadmap then shows the recommended course sequence and the credit load in each term. The interface also explains which assumptions or missing curriculum details may need an adviser's attention.

## The objective

The main goal is to find the shortest feasible route through the courses that remain in the selected study plan. Once the fastest route is fixed, the solver brings any still-outstanding failed course forward as early as the other rules allow. It then tries to keep the credit load steady from one term to the next without changing that shortest finish or crossing the student's selected limit.

The result is a clear starting point for a conversation between a student and an adviser. It turns a long list of course codes into a sequence the student can review term by term.

## The constraints

The plan includes only unfinished study-plan placements that have a matching catalog course. A course can appear only in a semester type shown by the source plan. Each semester stays within the selected credit-hour limit. A student must complete a prerequisite before the dependent course, while matched corequisites stay together. When one catalog course occupies multiple plan placements, the later placement follows the earlier one in a later term.

Courses already recorded as passed do not return to the plan. Courses marked as currently in progress are treated as passed before the first planned term, so the sample roadmap assumes those current courses are successful. A failed course that is still outstanding is marked as a retake and receives early placement priority after the fastest finish has been found.

## A route worth reviewing

The finished roadmap gives the student something more useful than a rough guess: a plan shaped by the actual structure of the SEMSTER study plan and the sample academic record. It helps reveal which prerequisites are driving the timeline, whether the credit limit is tight, and where a delayed course could have a wider effect.

This is a decision-support prototype, not an official registration decision. The sample student records are synthetic. Some source plan slots have no catalog match, and a few prerequisite values are unresolved. Course availability is inferred from each placement's position in the plan rather than a confirmed live timetable. The interface reports these gaps so an adviser can review them before treating a suggested sequence as final.
