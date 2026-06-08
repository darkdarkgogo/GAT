# Circuit GAT Design

## Goal

Build a small end-to-end project that converts a combinational logic circuit into a graph and uses a graph attention network (GAT) to predict the probability that each node is logic 1 under the assumption that all primary inputs are independent Bernoulli(0.5).

## Scope

- Circuit family: combinational logic only
- First demo circuit: 2-bit ripple-carry adder
- Representation: original gate-level netlist, not AIG
- Task: node-level regression
- Label: exact signal probability from exhaustive enumeration

## Graph Construction

- Nodes:
  - primary inputs (PI)
  - logic gates
- Directed edges:
  - one edge from each driving signal to each gate input that consumes it
- Graph type:
  - directed acyclic graph (DAG)

## Node Features

Each node uses only fixed structural input features:

- gate type one-hot over `[PI, XOR, AND, OR]`
- `fanin`
- `fanout`
- `level` (topological depth)

## Labels

For a circuit with primary inputs `x_1 ... x_n`, assume:

- inputs are independent
- `P(x_i = 1) = 0.5`

Enumerate all `2^n` input assignments, simulate every node, and compute:

- `y_i = P(node_i = 1)`

This is used as the supervised regression target.

## Model

- two `GATConv` layers
- ELU activation after the first layer
- linear regression head
- sigmoid output to keep predictions in `[0, 1]`

## Training

- loss: mean squared error
- optimizer: Adam
- device: CPU by default

## Deliverables

- gate-level netlist for a 2-bit ripple-carry adder
- circuit-to-graph conversion code
- exact label generation code
- GAT model definition
- training script with target-node reporting
- README with usage notes and source links
