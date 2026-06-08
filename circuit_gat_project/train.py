import argparse
import os
import random
import warnings

os.environ.setdefault("CUDA_VISIBLE_DEVICES", "")
warnings.filterwarnings("ignore", message="CUDA initialization:.*")

import torch
import torch.nn.functional as F

from circuit_graph import build_circuit_graph, default_netlist_path
from model import CircuitGATRegressor


def set_seed(seed):
    random.seed(seed)
    torch.manual_seed(seed)


def parse_args():
    parser = argparse.ArgumentParser(description="Train a GAT on a small combinational circuit graph.")
    parser.add_argument("--netlist", type=str, default=str(default_netlist_path()))
    parser.add_argument("--epochs", type=int, default=2000)
    parser.add_argument("--lr", type=float, default=0.01)
    parser.add_argument("--hidden", type=int, default=32)
    parser.add_argument("--heads", type=int, default=4)
    parser.add_argument("--dropout", type=float, default=0.0)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--target-node", type=str, default="N709")
    parser.add_argument("--max-exact-inputs", type=int, default=16)
    parser.add_argument("--monte-carlo-samples", type=int, default=20000)
    parser.add_argument("--show-all-nodes", action="store_true")
    return parser.parse_args()


def main():
    args = parse_args()
    set_seed(args.seed)

    data, metadata = build_circuit_graph(
        args.netlist,
        max_exact_inputs=args.max_exact_inputs,
        monte_carlo_samples=args.monte_carlo_samples,
        seed=args.seed,
    )
    model = CircuitGATRegressor(
        in_channels=data.x.size(1),
        hidden_channels=args.hidden,
        heads=args.heads,
        dropout=args.dropout,
    )
    optimizer = torch.optim.Adam(model.parameters(), lr=args.lr)

    model.train()
    for epoch in range(1, args.epochs + 1):
        optimizer.zero_grad()
        pred = model(data.x, data.edge_index)
        loss = F.mse_loss(pred, data.y)
        loss.backward()
        optimizer.step()

        if epoch % 100 == 0 or epoch == 1 or epoch == args.epochs:
            print(f"Epoch {epoch:03d} | MSE: {loss.item():.6f}")

    model.eval()
    with torch.no_grad():
        pred = model(data.x, data.edge_index).squeeze(1)
        truth = data.y.squeeze(1)

    print(f"\nCircuit: {metadata['netlist_name']}")
    print(
        f"Inputs={metadata['num_primary_inputs']}, Nodes={data.x.size(0)}, "
        f"Edges={data.edge_index.size(1)}, Labels={metadata['label_method']}"
    )
    print(f"Gate types: {metadata['gate_type_order']}")
    if args.show_all_nodes:
        print("Node predictions:")
        print(f"{'node':<8} {'truth':>10} {'pred':>10} {'abs_err':>10}")
        print("-" * 42)
        for idx, node_name in enumerate(metadata["node_names"]):
            true_val = truth[idx].item()
            pred_val = pred[idx].item()
            abs_err = abs(pred_val - true_val)
            print(f"{node_name:<8} {true_val:>10.4f} {pred_val:>10.4f} {abs_err:>10.4f}")

    if args.target_node not in metadata["node_names"]:
        raise ValueError(f"Unknown target node: {args.target_node}")

    target_idx = metadata["node_names"].index(args.target_node)
    print("\nHighlighted target node:")
    print(
        f"{args.target_node}: truth={truth[target_idx].item():.4f}, "
        f"pred={pred[target_idx].item():.4f}"
    )

    print("\nPrimary outputs:")
    for output_name, node_name in metadata["primary_outputs"].items():
        node_idx = metadata["node_names"].index(node_name)
        print(
            f"{output_name:<5} <- {node_name:<5} "
            f"(truth={truth[node_idx].item():.4f}, pred={pred[node_idx].item():.4f})"
        )


if __name__ == "__main__":
    main()
