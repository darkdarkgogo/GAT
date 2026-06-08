import os

import torch
import torch.nn.functional as F
from torch_geometric.datasets import Planetoid
from torch_geometric.nn import GATConv


dataset = Planetoid(root=os.path.expanduser("~/tmp/Cora"), name="Cora")
data = dataset[0]


class GATNet(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.gat1 = GATConv(
            in_channels=dataset.num_features,
            out_channels=8,
            heads=8,
            dropout=0.6,
        )
        self.gat2 = GATConv(
            in_channels=8 * 8,
            out_channels=dataset.num_classes,
            heads=1,
            concat=False,
            dropout=0.6,
        )

    def forward(self, x, edge_index):
        x = F.dropout(x, p=0.6, training=self.training)
        x = self.gat1(x, edge_index)
        x = F.elu(x)
        x = F.dropout(x, p=0.6, training=self.training)
        x = self.gat2(x, edge_index)
        return F.log_softmax(x, dim=1)


device = torch.device("cpu")
model = GATNet().to(device)
data = data.to(device)
optimizer = torch.optim.Adam(model.parameters(), lr=0.005, weight_decay=5e-4)


model.train()
for epoch in range(1, 201):
    optimizer.zero_grad()
    out = model(data.x, data.edge_index)
    loss = F.nll_loss(out[data.train_mask], data.y[data.train_mask])
    loss.backward()
    optimizer.step()

    if epoch % 20 == 0:
        print(f"Epoch {epoch:03d} | Loss: {loss.item():.4f}")


model.eval()
with torch.no_grad():
    logits = model(data.x, data.edge_index)
    pred = logits[data.test_mask].argmax(dim=1)
    truth = data.y[data.test_mask]
    acc = (pred == truth).float().mean().item()

print(f"测试集准确率：{acc * 100:.2f}%")
