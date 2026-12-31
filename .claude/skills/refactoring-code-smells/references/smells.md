# Code smells: detail

Each entry says what the smell is, why it costs you, how to confirm it, and which refactorings fix it. Names follow *Refactoring* (2nd ed.), chapter 3; the explanations are paraphrased.

## Contents
Mysterious Name · Duplicated Code · Long Function · Long Parameter List · Global Data · Mutable Data · Divergent Change · Shotgun Surgery · Feature Envy · Data Clumps · Primitive Obsession · Repeated Switches · Loops · Lazy Element · Speculative Generality · Temporary Field · Message Chains · Middle Man · Insider Trading · Large Class · Alternative Classes with Different Interfaces · Data Class · Refused Bequest · Comments

---

**Mysterious Name.** You read the name and still have to read the body. Cost: every reader pays the decoding cost again. Confirm: can you say what it does from the name alone? If you can't think of a good name, the design is often muddled; the naming difficulty is itself a signal. Fix: Change Function Declaration, Rename Variable, Rename Field.

**Duplicated Code.** The same structure in more than one place. Cost: every change must be made N times, and one copy always gets missed. Confirm: diff the suspected copies; look for near-duplicates that differ only in a constant or a step. Fix: Extract Function; if the copies are only similar, Slide Statements first to line up the shared part; in sibling subclasses, Pull Up Method.

**Long Function.** The longer a function, the harder it is to understand, and short functions with good names give readers a vocabulary. A strong cue: any block someone felt the need to comment, and any conditional or loop body. Fix: Extract Function (most of the time); Replace Temp with Query and Introduce Parameter Object / Preserve Whole Object to shrink what must be passed; Replace Function with Command when temps are too tangled; Decompose Conditional; Replace Conditional with Polymorphism for type switches; Split Loop for loops doing two things.

**Long Parameter List.** Hard to call, hard to read. Fix: Replace Parameter with Query (if the callee can get it itself); Preserve Whole Object; Introduce Parameter Object for args that travel together; Remove Flag Argument; Combine Functions into Class when several functions share the same parameters.

**Global Data.** Any code anywhere can change it and nobody can tell who did. Includes class-level statics and singletons. Fix: Encapsulate Variable so every access goes through a function you control, then narrow its scope (move it into a module or class).

**Mutable Data.** Updates in one place break assumptions somewhere else. Fix: Encapsulate Variable; Split Variable for variables reused for different purposes; Slide Statements + Extract Function to separate updating code; Separate Query from Modifier; Remove Setting Method; Replace Derived Variable with Query; Combine Functions into Class/Transform to limit where updates happen; Change Reference to Value.

**Divergent Change.** One module is edited for several unrelated reasons ("for a new database I change these three functions; for a new instrument, these four"). Fix: if the reasons form a sequence, Split Phase; otherwise Move Function to put each reason's code in its own module; Extract Class.

**Shotgun Surgery.** The opposite: one logical change requires many small edits across modules. Confirm with git co-change data. Fix: Move Function and Move Field to gather the scattered behaviour; Combine Functions into Class or Combine Functions into Transform; Split Phase; sometimes Inline Function/Inline Class first, to collect pieces before re-extracting.

**Feature Envy.** A function talks to another module's data more than its own. Fix: Move Function to where the data lives; if only part envies, Extract Function first. If it uses several modules, put it with the one it uses most. (Exception: patterns like Strategy and Visitor intentionally separate behaviour from data.)

**Data Clumps.** The same group of fields or params appears together (start/end dates, host/port/user). Test: delete one of them — do the others still make sense alone? If not, they want to be an object. Fix: Extract Class for fields, Introduce Parameter Object / Preserve Whole Object for params. Then look for behaviour to move onto the new class.

**Primitive Obsession.** Money as a float, phone numbers as strings, ranges as two ints, type codes as strings. Fix: Replace Primitive with Object; Replace Type Code with Subclasses then Replace Conditional with Polymorphism; Extract Class / Introduce Parameter Object for groups.

**Repeated Switches.** The same switch (or if-cascade) on the same type in several places. Adding a case means finding all of them. Fix: Replace Conditional with Polymorphism. (A single switch isn't the problem; the repeats are.)

**Loops.** Imperative loops hide the intent that pipelines make obvious (filter, map, group). Fix: Replace Loop with Pipeline.

**Lazy Element.** A function, class or hierarchy level that doesn't earn its keep: maybe it was meant to grow and didn't, or shrank after refactoring. Fix: Inline Function, Inline Class, Collapse Hierarchy.

**Speculative Generality.** Abstract classes, hooks, parameters and special cases built for a future that hasn't arrived. Tell-tale: the only users are tests. Fix: Collapse Hierarchy; Inline Function/Class; Change Function Declaration to remove unused params; Remove Dead Code.

**Temporary Field.** A field that's only set in some situations, so readers wonder why it's empty. Fix: Extract Class for the orphan fields and the code that uses them; Move Function; Introduce Special Case for the "not set" case.

**Message Chains.** `customer.getAccount().getPlan().getLimits().max` — the client is coupled to the whole navigation path. Fix: Hide Delegate at a sensible point in the chain; better, see what the client does with the result and Extract Function + Move Function to push that work down the chain.

**Middle Man.** Delegation is useful, but a class where most methods just forward is noise. Fix: Remove Middle Man; Inline Function for the few forwarding methods; Replace Superclass/Subclass with Delegate if the middle man is really a subtype.

**Insider Trading.** Modules exchanging data behind the scenes, increasing coupling. Fix: Move Function / Move Field to reduce the chatter; Hide Delegate to route it through a third module; Replace Subclass with Delegate or Replace Superclass with Delegate when a subclass knows too much about its parent.

**Large Class.** Too many fields, too much code; duplication thrives there. Look for fields with common prefixes/suffixes and for which methods use which fields: clusters reveal a hidden class. Fix: Extract Class; Extract Superclass; Replace Type Code with Subclasses. Look at how clients use it; client usage groups suggest the split.

**Alternative Classes with Different Interfaces.** Two classes that could substitute for each other but have different method signatures. Fix: Change Function Declaration to align; Move Function until protocols match; Extract Superclass if that creates duplication.

**Data Class.** Fields with getters/setters and nothing else; the behaviour that uses them lives in other classes. Fix: Encapsulate Record; Remove Setting Method for fields that shouldn't change; find where clients use the data and Move Function (after Extract Function) into the class. Exception: a deliberately immutable result record (e.g., the output of Split Phase) is fine as plain data.

**Refused Bequest.** A subclass doesn't want much of what it inherits. Mild cases are fine. Serious when the subclass reuses implementation but rejects the superclass interface. Fix: Push Down Method / Push Down Field to a sibling; Replace Subclass with Delegate or Replace Superclass with Delegate.

**Comments.** Not bad in themselves. But a comment explaining what a block does is a hint that the block wants to be a well-named function. Fix: Extract Function; Change Function Declaration; Introduce Assertion for stated assumptions. Keep comments that explain *why*, or that record uncertainty.
