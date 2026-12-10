"""The forge as proposals (step 4 of the forge and agent rework): one `Proposal` per change to the
registry, owning its draft contracts, its tests, its pull request and its state; the update
policy that decides which to open. Pure: no database, no network, no clock (`now` is an input).
"""
