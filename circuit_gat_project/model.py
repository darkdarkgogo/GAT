import torch
import torch.nn.functional as F
from torch_geometric.nn import GATConv


class CircuitGATRegressor(torch.nn.Module):
    def __init__(self, in_channels, hidden_channels=16, heads=4, dropout=0.2):
        super().__init__()
        self.dropout = dropout
        self.gat1 = GATConv(
            in_channels=in_channels,
            out_channels=hidden_channels,
            heads=heads,
            dropout=dropout,
        )
        self.gat2 = GATConv(
            in_channels=hidden_channels * heads,
            out_channels=hidden_channels,
            heads=1,
            concat=False,
            dropout=dropout,
        )
        self.regressor = torch.nn.Linear(hidden_channels, 1)

    def forward(self, x, edge_index):
        x = F.dropout(x, p=self.dropout, training=self.training)
        x = self.gat1(x, edge_index)
        x = F.elu(x)
        x = F.dropout(x, p=self.dropout, training=self.training)
        x = self.gat2(x, edge_index)
        x = self.regressor(x)
        return torch.sigmoid(x)
