// Offline tests of ToolbarGroupStore: the per-world, per-identity placement store and the fill
// rule. No game assemblies.
//
//     dotnet run --project tests/ToolbarGroupStore.Tests
//
// Prints one line per check and exits non-zero on a failure.

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using ClientPlugin.Logic;

var failures = 0;
var logs = new List<string>();
Action<string> log = logs.Add;

void Check(string name, bool passed)
{
    Console.WriteLine($"{(passed ? "ok  " : "FAIL")} {name}");
    if (!passed)
        failures++;
}

bool Same(IReadOnlyDictionary<int, string> got, params (int, string)[] want) =>
    got.Count == want.Length && want.All(w => got.TryGetValue(w.Item1, out var g) && g == w.Item2);

var root = Path.Combine(Path.GetTempPath(), "tgs-tests-" + Guid.NewGuid().ToString("N"));
Directory.CreateDirectory(root);
try
{
    var world = Guid.NewGuid();
    var other = Guid.NewGuid();
    const long alice = 1001;
    const long bob = 2002;

    // Fill rule
    Check(
        "fill an empty slot",
        ToolbarGroupStore.ShouldFill(slotEmpty: true, slotHoldsOurGroup: false)
    );
    Check("fill a slot holding our group", ToolbarGroupStore.ShouldFill(false, true));
    Check("leave a slot the player filled", !ToolbarGroupStore.ShouldFill(false, false));

    // Round trip across instances (reload from disk)
    var store = new ToolbarGroupStore(root, log);
    store.Set(world, alice, 2, "tools");
    store.Set(world, alice, 5, "mining");
    Check(
        "reload keeps the placement",
        Same(new ToolbarGroupStore(root, log).Placement(world, alice), (2, "tools"), (5, "mining"))
    );

    // Per identity
    store.Set(world, bob, 2, "combat");
    Check(
        "another identity is separate",
        Same(new ToolbarGroupStore(root, log).Placement(world, bob), (2, "combat"))
    );
    Check(
        "the first identity is unchanged",
        Same(new ToolbarGroupStore(root, log).Placement(world, alice), (2, "tools"), (5, "mining"))
    );

    // Per world
    Check(
        "another world is empty",
        new ToolbarGroupStore(root, log).Placement(other, alice).Count == 0
    );

    // Update a slot replaces
    store.Set(world, alice, 2, "building");
    Check(
        "updating a slot replaces the group",
        Same(
            new ToolbarGroupStore(root, log).Placement(world, alice),
            (2, "building"),
            (5, "mining")
        )
    );

    // Remove: a cleared slot stays cleared after reload
    store.Remove(world, alice, 2);
    Check(
        "a removed slot is gone and stays gone",
        Same(new ToolbarGroupStore(root, log).Placement(world, alice), (5, "mining"))
    );

    // Removing the last slot drops the file without error
    store.Remove(world, alice, 5);
    store.Remove(world, bob, 2);
    Check(
        "empty store reads back empty",
        new ToolbarGroupStore(root, log).Placement(world, alice).Count == 0
            && new ToolbarGroupStore(root, log).Placement(world, bob).Count == 0
    );

    // A damaged file is set aside as .bad (never silently overwritten), reads empty, and is logged
    var damaged = Guid.NewGuid();
    var damagedPath = Path.Combine(root, damaged.ToString("N") + ".xml");
    File.WriteAllText(damagedPath, "<World><Character this is not xml");
    logs.Clear();
    var overDamaged = new ToolbarGroupStore(root, log);
    Check("a damaged file reads back empty", overDamaged.Placement(damaged, alice).Count == 0);
    Check(
        "the damaged file was set aside as .bad",
        !File.Exists(damagedPath) && File.Exists(damagedPath + ".bad")
    );
    Check("the damaged file was logged", logs.Any(line => line.Contains(".bad")));
    // ...and a later Set writes a fresh file without touching the preserved .bad
    overDamaged.Set(damaged, alice, 0, "fresh");
    Check(
        "writing after a damaged file recovers it",
        Same(new ToolbarGroupStore(root, log).Placement(damaged, alice), (0, "fresh"))
            && File.Exists(damagedPath + ".bad")
    );

    // No stray temp files left behind
    Check("no .tmp files left", !Directory.EnumerateFiles(root, "*.tmp").Any());
}
finally
{
    try
    {
        Directory.Delete(root, true);
    }
    catch { }
}

Console.WriteLine(failures == 0 ? "PASS" : $"FAIL ({failures})");
return failures == 0 ? 0 : 1;
