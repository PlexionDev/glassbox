// R17: tests and the model never touch the network. Loaded with
// `node --import ./tests/model/no-network.ts --test`; any network attempt throws.
import net from "node:net";
import tls from "node:tls";

const blocked = (): never => {
  throw new Error("Network access is disabled in tests (RULES-GATE R17)");
};

globalThis.fetch = blocked as typeof fetch;
net.connect = blocked as typeof net.connect;
net.createConnection = blocked as typeof net.createConnection;
tls.connect = blocked as typeof tls.connect;
