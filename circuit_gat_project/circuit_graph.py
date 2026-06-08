import itertools
import json
import random
import re
from collections import defaultdict, deque
from pathlib import Path

import torch
from torch_geometric.data import Data


BENCH_GATE_PATTERN = re.compile(r"^\s*([A-Za-z0-9_]+)\s*=\s*([A-Za-z0-9_]+)\((.*)\)\s*$")
BENCH_INPUT_PATTERN = re.compile(r"^\s*INPUT\(([^)]+)\)\s*$", re.IGNORECASE)
BENCH_OUTPUT_PATTERN = re.compile(r"^\s*OUTPUT\(([^)]+)\)\s*$", re.IGNORECASE)
VERILOG_MODULE_PATTERN = re.compile(r"^\s*module\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(")
VERILOG_DECL_PATTERN = re.compile(r"^\s*(input|output|wire)\s+(.*)$", re.IGNORECASE)
VERILOG_GATE_PATTERN = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s+([A-Za-z_][A-Za-z0-9_]*)\s*\((.*)\)\s*$")
VERILOG_ASSIGN_PATTERN = re.compile(r"^\s*assign\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*([^;]+)\s*$", re.IGNORECASE)


def load_netlist(netlist_path):
    netlist_path = Path(netlist_path)
    if netlist_path.suffix.lower() == ".json":
        with open(netlist_path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    if netlist_path.suffix.lower() == ".bench":
        return parse_bench_netlist(netlist_path)
    if netlist_path.suffix.lower() == ".v":
        return parse_gate_level_verilog(netlist_path)
    raise ValueError(f"Unsupported netlist format: {netlist_path.suffix}")


def parse_bench_netlist(netlist_path):
    primary_inputs = []
    primary_outputs = []
    gates = []

    with open(netlist_path, "r", encoding="utf-8") as handle:
        for raw_line in handle:
            line = raw_line.split("#", 1)[0].strip()
            if not line:
                continue

            input_match = BENCH_INPUT_PATTERN.match(line)
            if input_match:
                primary_inputs.append(input_match.group(1).strip())
                continue

            output_match = BENCH_OUTPUT_PATTERN.match(line)
            if output_match:
                primary_outputs.append(output_match.group(1).strip())
                continue

            gate_match = BENCH_GATE_PATTERN.match(line)
            if gate_match:
                name = gate_match.group(1).strip()
                gate_type = gate_match.group(2).strip().upper()
                gate_inputs = [token.strip() for token in gate_match.group(3).split(",") if token.strip()]
                gates.append({"name": name, "type": gate_type, "inputs": gate_inputs})
                continue

            raise ValueError(f"Unrecognized BENCH line: {raw_line.rstrip()}")

    return {
        "name": netlist_path.stem,
        "description": f"Parsed from {netlist_path.name}",
        "source_reference": str(netlist_path),
        "primary_inputs": primary_inputs,
        "gates": gates,
        "primary_outputs": {output_name: output_name for output_name in primary_outputs},
    }


def split_verilog_names(payload):
    payload = payload.rstrip(";").strip()
    parts = []
    for token in payload.split(","):
        token = token.strip()
        if not token:
            continue
        if token.startswith("["):
            continue
        parts.append(token)
    return parts


def normalize_gate_type(gate_type):
    gate_type = gate_type.upper()
    alias_map = {
        "INV": "NOT",
    }
    return alias_map.get(gate_type, gate_type)


def parse_gate_level_verilog(netlist_path):
    with open(netlist_path, "r", encoding="utf-8") as handle:
        text = handle.read()

    text = re.sub(r"//.*", "", text)
    statements = []
    current = []
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            continue
        current.append(stripped)
        if stripped.endswith(";"):
            statements.append(" ".join(current))
            current = []
    if current:
        statements.append(" ".join(current))

    module_name = netlist_path.stem
    primary_inputs = []
    primary_outputs = []
    wires = set()
    gates = []
    known_outputs = set()

    for statement in statements:
        module_match = VERILOG_MODULE_PATTERN.match(statement)
        if module_match:
            module_name = module_match.group(1)
            continue

        if statement.startswith("endmodule"):
            continue

        decl_match = VERILOG_DECL_PATTERN.match(statement)
        if decl_match:
            decl_type = decl_match.group(1).lower()
            names = split_verilog_names(decl_match.group(2))
            if decl_type == "input":
                primary_inputs.extend(names)
            elif decl_type == "output":
                primary_outputs.extend(names)
            elif decl_type == "wire":
                wires.update(names)
            continue

        gate_match = VERILOG_GATE_PATTERN.match(statement.rstrip(";"))
        if gate_match:
            gate_type = normalize_gate_type(gate_match.group(1))
            instance_name = gate_match.group(2)
            ports = split_verilog_names(gate_match.group(3))
            if len(ports) < 2:
                raise ValueError(f"Gate instance has too few ports: {statement}")
            output_name = ports[0]
            input_names = ports[1:]
            gates.append(
                {
                    "name": output_name,
                    "instance": instance_name,
                    "type": gate_type,
                    "inputs": input_names,
                }
            )
            known_outputs.add(output_name)
            continue

        assign_match = VERILOG_ASSIGN_PATTERN.match(statement.rstrip(";"))
        if assign_match:
            output_name = assign_match.group(1).strip()
            rhs = assign_match.group(2).strip()
            if rhs in {"1'b0", "1'h0", "1'd0", "1'b1", "1'h1", "1'd1"}:
                const_name = f"CONST_{rhs[-1]}"
                gates.append(
                    {
                        "name": output_name,
                        "instance": f"assign_{output_name}",
                        "type": "BUF",
                        "inputs": [const_name],
                    }
                )
            else:
                gates.append(
                    {
                        "name": output_name,
                        "instance": f"assign_{output_name}",
                        "type": "BUF",
                        "inputs": [rhs],
                    }
                )
            known_outputs.add(output_name)
            continue

        raise ValueError(f"Unrecognized Verilog statement: {statement}")

    if len(known_outputs) != len(gates):
        raise ValueError("Parser found multiple gate instances driving the same output signal.")

    return {
        "name": module_name,
        "description": f"Parsed from {netlist_path.name}",
        "source_reference": str(netlist_path),
        "primary_inputs": primary_inputs,
        "gates": gates,
        "primary_outputs": {name: name for name in primary_outputs},
        "wires": sorted(wires),
    }


def node_specs_from_netlist(netlist):
    node_specs = {}
    for name in netlist["primary_inputs"]:
        node_specs[name] = {"type": "PI", "inputs": []}
    for gate in netlist["gates"]:
        node_specs[gate["name"]] = {"type": gate["type"], "inputs": list(gate["inputs"])}
    return node_specs


def build_adjacency(node_specs):
    successors = defaultdict(list)
    indegree = {name: 0 for name in node_specs}
    for node_name, spec in node_specs.items():
        for parent in spec["inputs"]:
            successors[parent].append(node_name)
            indegree[node_name] += 1
    return successors, indegree


def topological_order(node_specs):
    successors, indegree = build_adjacency(node_specs)
    queue = deque([name for name, degree in indegree.items() if degree == 0])
    order = []

    while queue:
        node = queue.popleft()
        order.append(node)
        for child in successors[node]:
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)

    if len(order) != len(node_specs):
        raise ValueError("Circuit graph is not a DAG.")

    return order, successors


def logic_eval(gate_type, inputs):
    if gate_type == "PI":
        raise ValueError("PI values are assigned directly and should not be evaluated as gates.")
    if gate_type == "XOR":
        result = 0
        for value in inputs:
            result ^= value
        return result
    if gate_type == "AND":
        return int(all(inputs))
    if gate_type == "OR":
        return int(any(inputs))
    if gate_type == "NAND":
        return int(not all(inputs))
    if gate_type == "NOR":
        return int(not any(inputs))
    if gate_type == "NOT":
        if len(inputs) != 1:
            raise ValueError("NOT gate expects one input.")
        return int(not inputs[0])
    if gate_type == "BUF":
        if len(inputs) != 1:
            raise ValueError("BUF gate expects one input.")
        return int(inputs[0])
    raise ValueError(f"Unsupported gate type: {gate_type}")


def simulate_once(node_specs, order, input_assignment):
    values = {}
    for node_name in order:
        spec = node_specs[node_name]
        if spec["type"] == "PI":
            values[node_name] = int(input_assignment[node_name])
        else:
            parent_values = [values[parent] for parent in spec["inputs"]]
            values[node_name] = logic_eval(spec["type"], parent_values)
    return values


def exact_signal_probabilities(netlist):
    node_specs = node_specs_from_netlist(netlist)
    order, _ = topological_order(node_specs)
    primary_inputs = netlist["primary_inputs"]
    counts = {name: 0 for name in node_specs}
    total = 0

    for bits in itertools.product([0, 1], repeat=len(primary_inputs)):
        assignment = dict(zip(primary_inputs, bits))
        values = simulate_once(node_specs, order, assignment)
        for node_name, value in values.items():
            counts[node_name] += int(value)
        total += 1

    probabilities = {name: counts[name] / total for name in counts}
    return probabilities


def monte_carlo_signal_probabilities(netlist, num_samples=20000, seed=7):
    rng = random.Random(seed)
    node_specs = node_specs_from_netlist(netlist)
    order, _ = topological_order(node_specs)
    primary_inputs = netlist["primary_inputs"]
    counts = {name: 0 for name in node_specs}

    for _ in range(num_samples):
        assignment = {name: rng.randint(0, 1) for name in primary_inputs}
        values = simulate_once(node_specs, order, assignment)
        for node_name, value in values.items():
            counts[node_name] += int(value)

    probabilities = {name: counts[name] / num_samples for name in counts}
    return probabilities


def compute_levels(node_specs, order):
    levels = {}
    for node_name in order:
        parents = node_specs[node_name]["inputs"]
        levels[node_name] = 0 if not parents else 1 + max(levels[parent] for parent in parents)
    return levels


def gate_type_order_for(node_specs):
    gate_types = sorted({spec["type"] for spec in node_specs.values() if spec["type"] != "PI"})
    return ["PI"] + gate_types


def build_feature_tensor(node_specs, order, successors, levels, gate_type_order):
    features = []
    for node_name in order:
        spec = node_specs[node_name]
        gate_onehot = [1.0 if spec["type"] == gate_type else 0.0 for gate_type in gate_type_order]
        fanin = float(len(spec["inputs"]))
        fanout = float(len(successors[node_name]))
        level = float(levels[node_name])
        features.append(gate_onehot + [fanin, fanout, level])
    return torch.tensor(features, dtype=torch.float32)


def build_edge_index(node_specs, order):
    node_to_idx = {name: idx for idx, name in enumerate(order)}
    edges = []
    for node_name in order:
        for parent in node_specs[node_name]["inputs"]:
            edges.append((node_to_idx[parent], node_to_idx[node_name]))
    if not edges:
        raise ValueError("Circuit graph has no edges.")
    return torch.tensor(edges, dtype=torch.long).t().contiguous()


def build_circuit_graph(netlist_path, max_exact_inputs=16, monte_carlo_samples=20000, seed=7):
    netlist = load_netlist(netlist_path)
    node_specs = node_specs_from_netlist(netlist)
    order, successors = topological_order(node_specs)
    levels = compute_levels(node_specs, order)
    gate_type_order = gate_type_order_for(node_specs)

    if len(netlist["primary_inputs"]) <= max_exact_inputs:
        probabilities = exact_signal_probabilities(netlist)
        label_method = "exact"
    else:
        probabilities = monte_carlo_signal_probabilities(
            netlist,
            num_samples=monte_carlo_samples,
            seed=seed,
        )
        label_method = f"monte_carlo({monte_carlo_samples})"

    x = build_feature_tensor(node_specs, order, successors, levels, gate_type_order)
    edge_index = build_edge_index(node_specs, order)
    y = torch.tensor([[probabilities[name]] for name in order], dtype=torch.float32)

    data = Data(x=x, edge_index=edge_index, y=y)
    metadata = {
        "netlist_name": netlist["name"],
        "node_names": order,
        "probabilities": probabilities,
        "primary_outputs": netlist.get("primary_outputs", {}),
        "source_reference": netlist.get("source_reference"),
        "gate_type_order": gate_type_order,
        "label_method": label_method,
        "num_primary_inputs": len(netlist["primary_inputs"]),
    }
    return data, metadata


def default_netlist_path():
    return Path(__file__).resolve().parent / "netlists" / "c5315.v"
