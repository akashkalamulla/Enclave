# Refactoring catalogue (summary)

Grouped as in *Refactoring* 2nd ed. (chapters 6–12). For each refactoring: when to use it, its mechanics in a few steps (run the tests after each step), and its inverse. Everything here is paraphrased. The general rule for mechanics is to make the smallest possible change, test, and commit.

## Contents
1. A first set (most-used)
2. Encapsulation
3. Moving features
4. Organizing data
5. Simplifying conditional logic
6. Refactoring APIs
7. Dealing with inheritance

---

## 1. A first set

| Refactoring | Use when | Mechanics (brief) | Inverse |
|---|---|---|---|
| Extract Function | A fragment needs a name; you must read it to know what it does | New function named for *intent*; copy code; pass used locals as params, return modified one; replace original with call | Inline Function |
| Inline Function | Body is as clear as the name; or to regroup badly split code | Check not polymorphic; replace each call with body; delete | Extract Function |
| Extract Variable | Complex expression needs a name | Declare immutable variable for the subexpression; replace uses | Inline Variable |
| Inline Variable | Name says no more than the expression | Make sure RHS has no side effects; replace refs; remove | Extract Variable |
| Change Function Declaration (Rename Function, Add/Remove Parameter) | Name or params are wrong | Simple: edit declaration and all callers. Migration: extract new function, make old delegate, migrate callers, inline old | — |
| Encapsulate Variable | Widely accessed mutable data | Create get/set functions; route all access through them; restrict visibility | — |
| Rename Variable | Name doesn't communicate | Encapsulate first if widely used; rename; test | — |
| Introduce Parameter Object | Params that travel together | Create a value type; add as param; move fields over one by one; remove old params | — |
| Combine Functions into Class | Group of functions operating on the same data | Encapsulate the shared record; move each function into a class | — |
| Combine Functions into Transform | Derived values computed in many places from read-only data | Function that copies the input and adds derived fields; move each derivation in | — |
| Split Phase | Code does two sequential things (parse, then compute) | Extract second phase into a function; introduce intermediate data structure; move phase-1 work to produce it | — |

## 2. Encapsulation

| Refactoring | Use when | Mechanics (brief) | Inverse |
|---|---|---|---|
| Encapsulate Record | Mutable record/dict shared widely | Wrap in class with accessors; replace raw access; consider deep copy on read | — |
| Encapsulate Collection | Getter returns the live collection | Add add/remove methods; getter returns copy or read-only view; no setter for the whole collection | — |
| Replace Primitive with Object | A primitive carries behaviour or rules (money, phone, priority) | Encapsulate; create value class; change setter/getter to use it; add behaviour | — |
| Replace Temp with Query | Temp holds a computed value used in several places | Make sure it's assigned once; Extract Function for the expression; replace temp | — |
| Extract Class | Class doing two jobs; fields cluster | New class; link from old; Move Field and Move Function one at a time | Inline Class |
| Inline Class | Class no longer pulls its weight | Move all features into the absorbing class; delete | Extract Class |
| Hide Delegate | Clients navigate through an object to its delegate | Add delegating method on the server; switch clients; remove accessor if possible | Remove Middle Man |
| Remove Middle Man | Server is mostly forwarding | Add getter for delegate; clients call delegate directly; remove forwarders | Hide Delegate |
| Substitute Algorithm | A clearer algorithm exists | Make sure the old one is in a single function; write tests; swap in new one | — |

## 3. Moving features

| Refactoring | Use when | Mechanics (brief) | Inverse |
|---|---|---|---|
| Move Function | Function references another context more than its own | Copy to target, adapt; make source delegate; then inline the delegate | — |
| Move Field | Field is used more by another class, or always passed alongside it | Encapsulate; create target field; switch accessors; remove source field | — |
| Move Statements into Function | The same statements accompany every call | Slide statements next to call; extract or inline into callee | Move Statements to Callers |
| Move Statements to Callers | Callers need to vary part of a shared function | Extract the varying part, inline at each caller | Move Statements into Function |
| Replace Inline Code with Function Call | Inline code duplicates an existing function | Replace with call | — |
| Slide Statements | Related code is scattered | Move lines together, checking they don't interfere (data dependencies, side effects) | — |
| Split Loop | One loop does two things | Duplicate the loop; remove one job from each; then extract each | — |
| Replace Loop with Pipeline | Loop is really filter/map/reduce | Create pipeline from the collection; convert each step; remove loop | — |
| Remove Dead Code | Code is unused | Delete it (VCS remembers) | — |

## 4. Organizing data

| Refactoring | Use when | Mechanics (brief) | Inverse |
|---|---|---|---|
| Split Variable | A variable is assigned for more than one purpose | Rename at first assignment; make immutable; give each use its own variable | — |
| Rename Field | Field name doesn't fit | Encapsulate record if widely used; rename; update accessors | — |
| Replace Derived Variable with Query | A stored value can be calculated | Add assertion comparing stored vs calculated; switch readers to calculation; remove storage | — |
| Change Reference to Value | Inner object is small and should be immutable | Make immutable; equality by value; replace setters with new instances | Change Value to Reference |
| Change Value to Reference | Many copies of the same entity must share updates | Create a repository/registry; constructors look up the shared instance | Change Reference to Value |

## 5. Simplifying conditional logic

| Refactoring | Use when | Mechanics (brief) | Inverse |
|---|---|---|---|
| Decompose Conditional | Complex condition with complex legs | Extract condition and each leg into named functions | — |
| Consolidate Conditional Expression | Several checks with the same result | Combine with and/or; then extract to a named predicate | — |
| Replace Nested Conditional with Guard Clauses | Special cases buried in nesting | Turn each exceptional check into an early return; keep normal path flat | — |
| Replace Conditional with Polymorphism | Switch on type, possibly repeated | Create class per case (or strategy map); move each leg into an override; base handles default | — |
| Introduce Special Case | Many callers check for the same special value (null, "unknown") | Create special-case object with sensible behaviour; return it instead of the special value | — |
| Introduce Assertion | Code assumes something is true | Add an assertion for the assumption (programmer error only, not user input) | — |

## 6. Refactoring APIs

| Refactoring | Use when | Mechanics (brief) | Inverse |
|---|---|---|---|
| Separate Query from Modifier | A function returns a value and has side effects | Copy as pure query; make original call query and return its result; remove return from modifier | — |
| Parameterize Function | Several functions differ only in a literal | Pick one; add param for the literal; replace others with calls | — |
| Remove Flag Argument | Boolean/enum arg selects behaviour, usually passed as a literal | Create explicit function per flag value; switch callers | — |
| Preserve Whole Object | Caller unpacks values from an object to pass them | Pass the whole object; callee pulls what it needs | — |
| Replace Parameter with Query | Callee can derive a param itself | Extract the derivation into callee; remove param | Replace Query with Parameter |
| Replace Query with Parameter | Function reaches out to something you want to decouple (global, clock, config) | Extract the reference into a variable; extract rest of body; inline at callers so caller passes it | Replace Parameter with Query |
| Remove Setting Method | Field shouldn't change after construction | Provide via constructor; remove setter; make field immutable | — |
| Replace Constructor with Factory Function | Constructor limits (name, subclass choice, caching) | Create factory function; switch callers; restrict constructor | — |
| Replace Function with Command | Function is complex and needs undo, parameter building, or internal decomposition | Class with an execute method; move function in; turn params and locals into fields as useful | Replace Command with Function |
| Replace Command with Function | Command object is overkill | Extract construct+execute into a function; inline helpers | Replace Function with Command |

## 7. Dealing with inheritance

| Refactoring | Use when | Mechanics (brief) | Inverse |
|---|---|---|---|
| Pull Up Method | Same method in sibling subclasses | Make identical; move to superclass; delete copies | Push Down Method |
| Pull Up Field | Same field in siblings | Rename to match; move to superclass | Push Down Field |
| Pull Up Constructor Body | Common constructor code in subclasses | Superclass constructor; call it; move shared statements | — |
| Push Down Method | Method only relevant to some subclasses | Copy into those subclasses; remove from superclass | Pull Up Method |
| Push Down Field | Field only used by some subclasses | Declare in those subclasses; remove from superclass | Pull Up Field |
| Replace Type Code with Subclasses | Type code drives behaviour | Self-encapsulate type code; subclass per value; factory returns the right one | Remove Subclass |
| Remove Subclass | Subclasses do too little | Replace with a field on the superclass; factory sets it | Replace Type Code with Subclasses |
| Extract Superclass | Two classes share features | New superclass; Pull Up members | — |
| Collapse Hierarchy | Super and sub are barely different | Merge into one class | — |
| Replace Subclass with Delegate | Inheritance used for one axis of variation, or ties too tightly | Delegate class per variation; host forwards to it; remove subclass | — |
| Replace Superclass with Delegate | Subclass inherits operations that don't fit (e.g., Stack extends List) | Field holding former superclass; forward needed methods; drop inheritance | — |

## Common sequences

- **Untangle a long function:** Rename → Extract Variable → Extract Function (per block) → Replace Temp with Query → Decompose Conditional → Split Loop / Replace Loop with Pipeline.
- **Kill a type switch:** Extract Function per leg → Replace Type Code with Subclasses → Replace Conditional with Polymorphism → Remove Dead Code.
- **Give data a home:** Encapsulate Record → Move Function (toward data) → Extract Class.
- **Safe API change:** Change Function Declaration (migration form) → deprecate → delete in a later release.
- **Reduce coupling to a global/clock/config:** Encapsulate Variable → Replace Query with Parameter at the boundary.
