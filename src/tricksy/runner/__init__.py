"""What takes the bots' turns (ROADMAP.md 6.7, DESIGN.md §13.4).

``tricksy.bots`` chooses a move and does no I/O; this package does the I/O around it. It plays over
the public API like any other client, and touches the table for one thing only: signing a bot in.
"""
