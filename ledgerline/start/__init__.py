"""`ledgerline start`: from a clone to a running, registered miner, one step at a time.

`site/public/miner.sh` (served as https://ledgerlinesubnet.com/miner.sh) clones the repository and
runs this command. Every step first looks at what is already done, so it can be run again at any
time: to go on after a stop, to update, or to change the model. `flow.py` is the order of steps.
"""
