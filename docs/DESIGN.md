# Seatweave data flow

The topology package defines queue and expert capacities, coordinates and linear seat offsets. Capture keeps logical evidence separate from transport ownership. Projection produces an integral candidate and exposes constraint and quality reports. Media issues an immutable document only after validation. It binds the card to a destination topology and epoch.

The rack owns current residency, per-queue cursors and the install transition. A dispatch selects an actual seat in the active layout, records its warm status and updates cache state. That single dispatch produces one immutable revision. The journal stores captures, cards, rack snapshots and committed events. Its transaction covers both mutable rack state and new events, so a failed write cannot become an unrecorded routing change. CLI and HTTP use the same workflow methods.

The benchmark samples end-to-end capture and projection throughput and memory. Fuzz checks that normalized transport replays are stable and contradictory inputs are rejected. Long probes are separate from quick regression tests.
