# Circuit GAT Project

This project builds a graph neural network pipeline for a real combinational benchmark circuit.

## What it does

- Loads a real gate-level `Verilog` netlist such as `c5315.v`
- Converts the circuit into a directed graph
- Uses node features based on gate type and structure
- Computes node signal probabilities
  - exactly for small circuits
  - with Monte Carlo simulation for larger circuits
- Trains a `GAT` model to regress each node's probability of being logic `1`

## Circuit-to-Graph Definition

- **Nodes**: primary inputs and logic gates
- **Edges**: directed wire connections from source node to sink gate
- **Node features**:
  - gate type one-hot over the gate types present in the netlist
  - `fanin`
  - `fanout`
  - `level`
- **Labels**:
  - exact `P(node = 1)` for small circuits
  - Monte Carlo estimated `P(node = 1)` for larger circuits

## Files

- `netlists/c5315.v` - gate-level Verilog netlist for the ISCAS85 `c5315` circuit
- `circuit_graph.py` - Verilog/BENCH parsing, simulation, graph building
- `model.py` - GAT regressor
- `train.py` - train and report predictions

## Run

Use the working `d2l` environment that already has `torch` and `torch_geometric`:

```powershell
C:\Users\acer\.conda\envs\d2l\python.exe E:\桌面\GNN\circuit_gat_project\train.py
```

Choose a node to highlight:

```powershell
C:\Users\acer\.conda\envs\d2l\python.exe E:\桌面\GNN\circuit_gat_project\train.py --target-node N709
```

Print every node prediction:

```powershell
C:\Users\acer\.conda\envs\d2l\python.exe E:\桌面\GNN\circuit_gat_project\train.py --show-all-nodes
```

## Open-source circuit references

- ISCAS85 benchmark list:
  [https://www.eecg.toronto.edu/~ece1767/project/iscas.html](https://www.eecg.toronto.edu/~ece1767/project/iscas.html)
- Generic gate Verilog repository with `c5315.v`:
  [https://github.com/jpsety/verilog_benchmark_circuits](https://github.com/jpsety/verilog_benchmark_circuits)
