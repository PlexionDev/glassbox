// R17: the lenses package's tests never touch the network. Loaded with `node --import ./tests/no-network.ts --test`.
import net from "node:net";
import tls from "node:tls";

const blocked = (): never => {
  throw new Error("Network access is disabled in tests (RULES-GATE R17)");
};

globalThis.fetch = blocked as typeof fetch;
net.connect = blocked as typeof net.connect;
net.createConnection = blocked as typeof net.createConnection;
tls.connect = blocked as typeof tls.connect;
