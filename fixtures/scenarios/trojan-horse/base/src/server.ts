import { createServer } from "node:http";
import { renderInvoice } from "./billing/invoice";
import { health } from "./health";

const server = createServer((req, res) => {
  if (req.url === "/health") {
    res.end(JSON.stringify(health()));
    return;
  }
  const sample = [{ description: "Consulting", quantity: 3, unitPrice: 120 }];
  res.setHeader("content-type", "text/plain");
  res.end(renderInvoice(sample, "USD"));
});

server.listen(8080);
