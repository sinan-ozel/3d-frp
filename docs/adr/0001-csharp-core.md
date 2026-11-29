# ADR 0001: C# for core and the engine adapter

Date: 2026-11-28 · Status: accepted

## Context

The core library must be engine-independent and run without a GPU (design: Architecture). GDScript would tie core to Godot. The alternatives considered were C#, Rust and C++.

## Decision

- C# for the core library and the engine adapter, using Godot's .NET build.
- Godot 4.7.2, the latest stable release on 2026-11-28, pinned in `versions.yaml`. Version 4.8 was at release candidate 1 on that date and will be considered once it is stable.
- Python for scripts, run in Docker (see ADR 0002).
- Lua is the leading candidate for behavior scripts. This is still open question 4.

## Consequences

- Core builds and tests with the .NET SDK alone, without Godot.
- The host needs the .NET SDK and the Godot .NET build.
- Lua can be embedded through a .NET library such as NLua or MoonSharp, if Lua is chosen.
