# Dependency-breaking techniques

Named as in *Working Effectively with Legacy Code*, chapter 25; the descriptions are paraphrased. Use them to get code under test with minimal risk. Most of them are safe to do without tests if you preserve signatures and lean on the compiler. Once tests exist, clean up any awkwardness they introduced.

## Quick chooser

| Obstacle | Try first | Alternatives |
|---|---|---|
| Constructor creates a collaborator with `new` | Parameterize Constructor | Extract and Override Factory Method, Supersede Instance Variable |
| Constructor/method calls a singleton or static | Introduce Static Setter (singleton) | Encapsulate Global References, Replace Global Reference with Getter, Introduce Instance Delegator |
| Method calls a problematic method internally | Extract and Override Call | Subclass and Override Method, Parameterize Method |
| Parameter type is hard to construct | Extract Interface | Adapt Parameter, Primitivize Parameter, pass null (in a test, if it's unused on the tested path) |
| Concrete class used everywhere, needs a fake | Extract Interface | Extract Implementer |
| Logic you want to test lives in a class that can't be built | Expose Static Method | Break Out Method Object, Pull Up Feature, Push Down Dependency |
| Huge method you can't test | Break Out Method Object | Sprout/Wrap (see SKILL.md) |
| Global variables | Encapsulate Global References | Replace Global Reference with Getter |
| C/C++ functions or link-time dependencies | Link Substitution | Replace Function with Function Pointer, Definition Completion, Text Redefinition (preprocessor) |
| C++ templates | Template Redefinition | — |
| Dynamic languages (Ruby, Python, JS) | Text Redefinition / monkeypatch in test | Parameterize Method |
| Instance variable created in constructor (C++) | Supersede Instance Variable | Parameterize Constructor |
| Getter that lazily creates a heavy object | Extract and Override Getter | Parameterize Constructor |
| Dependency only matters in one subclass | Push Down Dependency | Subclass and Override Method |

## Techniques

**Adapt Parameter.** A parameter's type is awkward (e.g., a framework request object) and you can't extract an interface from it. Make your own narrow interface describing what the method needs, write an adapter that wraps the real type, and change the method to take your interface. Tests pass a fake. Risk: low if the adapter is thin.

**Break Out Method Object.** A long method uses lots of instance data and locals. Create a class whose constructor takes the original object (and the method's args); move the method body to a `run()` method; locals become fields. Now you can test it and extract freely. Preserve signatures carefully.

**Definition Completion.** (C/C++) Give alternative definitions to declared functions or class members in a test-only file, so tests link against your fakes.

**Encapsulate Global References.** Group globals into a class; replace direct references with references through an instance of that class. Tests can then supply different instances.

**Expose Static Method.** The method doesn't use instance data but sits in a class you can't instantiate. Make it static (or a free function) and test it directly. It's a first step; you can move it to a better home later.

**Extract and Override Call.** Extract the problematic call into a new protected/virtual method; in a testing subclass, override it to do something harmless or to record the call.

**Extract and Override Factory Method.** The constructor creates its collaborators. Move the creation into a factory method; override it in a testing subclass. (Not usable in languages where constructors can't call overridable methods safely, e.g., C++.)

**Extract and Override Getter.** Like the factory method, but for a lazily created field: access the object through a getter that tests override. Useful in C++ where the factory version doesn't work.

**Extract Implementer.** You want an interface but the class's name is the natural interface name. Turn the class into an interface and move the implementation into a new concrete class. More work than Extract Interface.

**Extract Interface.** Create an interface with the methods you use; make the class implement it; change parameters/fields to the interface type. Tests provide a fake. The safest and most common technique; lean on the compiler.

**Introduce Instance Delegator.** Static methods are called everywhere. Add instance methods that delegate to the statics, then change callers you're testing to call through an instance you can replace.

**Introduce Static Setter.** A singleton blocks testing. Add a static setter (often test-only) to replace the instance; relax the constructor's visibility. Reset the singleton in test teardown. A tactical step; it makes the global more visible but more controllable.

**Link Substitution.** Replace a whole library at link time (C/C++, or module path tricks in other languages) with a test version.

**Parameterize Constructor.** The constructor creates an object internally. Add a constructor that accepts it; make the old constructor delegate, passing the default. Callers don't change; tests use the new one.

**Parameterize Method.** A method creates an object internally. Add a parameter for it; keep the original signature delegating with the default.

**Primitivize Parameter.** As a last resort when a parameter type is impossible to construct: create a free function or static that takes primitives and does the work; have the original method call it. Leaves some awkwardness; use only when needed.

**Pull Up Feature.** The methods you want to test are in a class with dependencies that are elsewhere in the class. Pull the methods (and what they need) into a new abstract superclass; make a testing subclass of it.

**Push Down Dependency.** The problem dependencies are confined to a few methods. Make the class abstract, push those methods into a new production subclass, and create a testing subclass with harmless versions.

**Replace Function with Function Pointer.** (C) Replace direct calls with calls through function pointers that tests can redirect.

**Replace Global Reference with Getter.** Replace each use of a global with a call to a getter on the class; override the getter in a testing subclass.

**Subclass and Override Method.** The core OO technique: in a test, subclass the class and override the method that does the problematic thing. Make it protected/virtual if needed.

**Supersede Instance Variable.** (C++ mostly) Add a method that replaces an instance variable after construction; use it only in tests. Delete the old object carefully.

**Template Redefinition.** (C++) Make a class a template over the dependency type; instantiate with a fake in tests.

**Text Redefinition.** (Interpreted languages) Redefine a method or class in the test file after loading the production code. In Python/JS, this is monkeypatching or module mocking. Limit its scope with fixtures.

## Safety rules while there are no tests

- Copy whole signatures rather than retyping them (Preserve Signatures).
- Let the compiler find all uses (Lean on the Compiler); in dynamic languages, use search plus temporarily renamed symbols.
- One goal per edit; commit after each mechanical step.
- Prefer IDE-automated refactorings.
- Don't improve the design while breaking dependencies. Do that later, with tests.
