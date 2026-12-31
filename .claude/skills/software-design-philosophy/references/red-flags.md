# Red flags: detail

The red-flag names come from *A Philosophy of Software Design*; the explanations and examples are paraphrased. For each red flag: what it looks like, the root cause, and the fix.

**Shallow Module.** The interface costs callers nearly as much to learn as the implementation would. Example: a `LinkedListWrapper` exposing every list operation; Java-style stacks of `FileInputStream` → `BufferedInputStream` → `ObjectInputStream` just to read objects. Cause: decomposing into too many small pieces ("classitis"). Fix: merge related small classes; give the module a richer, simpler API; make the common case (buffering) the default.

**Information Leakage.** One design decision is reflected in several modules, so changing it means changing all of them. Can be explicit (shared interface knowledge) or implicit/back-door (two modules both know a file format). Cause: decomposition by steps rather than by knowledge. Fix: merge the modules, or extract a new module that owns the decision and hides it from both.

**Temporal Decomposition.** Structure mirrors the time order of operations: `RequestReader`, `RequestParser`, `ResponseWriter`. Each needs the same knowledge, so it leaks. Fix: organise around the knowledge needed (one HTTP module that both parses and formats), even if that means one module participates at several times.

**Overexposure.** An API makes callers learn about rarely used features to use common ones (e.g., having to set a buffering option every time). Fix: sensible defaults; separate advanced options; make the common case need no configuration.

**Pass-Through Method.** A method whose body just calls another method with a similar signature. It adds interface without adding functionality, and is a sign that responsibilities are split badly between classes. Fix: expose the lower class directly; move responsibility so each class has a distinct one; or merge the classes. (Dispatchers that choose among implementations are fine; they add a decision.)

**Pass-through variables** (related). A value threaded through many methods that don't use it, only to reach a deep one. Fix: a shared context object created at startup and stored in the objects that need it (keep it immutable where possible), or reconsider the layering.

**Repetition.** The same non-trivial code shows up again and again. Cause: missing abstraction. Fix: extract a method or module, or restructure so the snippet only needs to run in one place.

**Special-General Mixture.** A general-purpose mechanism contains code specialised for one use (e.g., a text class with UI-specific delete-selection logic). Fix: push special-purpose code up into the caller (or down into specialised modules); keep the general mechanism clean and reusable.

**Conjoined Methods.** You can't understand one method without reading another, because each depends on the other's internals. Often created by splitting a function by length. Fix: rejoin, or re-split along a real abstraction boundary so each piece is independently understandable.

**Comment Repeats Code.** All the information in the comment is obvious from the code next to it. Fix: write comments that use different words than the code and add information: intent, units, invariants, boundary conditions, why.

**Implementation Documentation Contaminates Interface.** Interface comment describes implementation details callers don't need. Fix: move implementation notes inside the body; keep the interface comment to what callers must know.

**Vague Name.** A name that could mean many things (`count`, `status`, `flag`, `result`, `blinkStatus`). Fix: choose a name that creates a precise image (`numActiveIndexlets`, `cursorVisible`). Precision matters most for things used far from their definition.

**Hard to Pick Name.** If you struggle to find a name that's precise, intuitive and not too long, the entity may not have a clean design. Fix: revisit the design; split or merge until each entity has one clear purpose.

**Hard to Describe.** The interface comment needed to describe a method or variable completely is long. Fix: simplify the interface or rethink the responsibility. Simple abstractions have short, complete descriptions.

**Nonobvious Code.** A reader's quick guess about what code does would be wrong, or they need to read far afield to understand it. Common causes: event-driven programming without docs on who handles what, generic containers (`Pair<Integer, Boolean>`) used instead of named types, declarations with a different type than allocations, code that violates reader expectations. Fix: name things precisely, use specific types, document non-obvious flows, use white space and structure, and follow established conventions.

## Bonus checks from the book's guidance

- **Too many exceptions** thrown or caught: apply define-out / mask / aggregate / crash.
- **Configuration parameters** that could be computed: pull complexity down.
- **Decorators** that add one small feature to a big interface: consider adding the feature to the base class, merging it into the use site, or merging with an existing decorator.
- **Interface vs. implementation mismatch**: the interface shouldn't mirror internal representation (e.g., a text class with line-based API when callers think in positions/ranges).
- **Inconsistency**: similar things done differently. Codify conventions and enforce them automatically (linters, code review).
