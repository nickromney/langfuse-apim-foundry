"""Print the gateway configuration: config/apim.json with its policies inlined.

Usage: render_gateway.py OPENID_CONFIGURATION JWKS
"""

import json
import sys
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

CONFIG = Path(__file__).resolve().parent.parent / "config"


def render(issuer, jwks):
    keys = "".join(
        f"<key id={quoteattr(key['kid'])} n={quoteattr(key['n'])} e={quoteattr(key['e'])} />"
        for key in jwks["keys"]
        if key["kty"] == "RSA"
    )
    if not keys:
        raise SystemExit("the cluster publishes no RSA signing key")
    config = json.loads((CONFIG / "apim.json").read_text())
    for api in config["apis"].values():
        policy = (CONFIG / "policies" / api.pop("policies_file")).read_text()
        api["policies_xml"] = policy.replace("@@SIGNING_KEYS@@", keys).replace("@@ISSUER@@", escape(issuer))
    return config


if __name__ == "__main__":
    openid, jwks = (json.loads(Path(path).read_text()) for path in sys.argv[1:])
    print(json.dumps(render(openid["issuer"], jwks), indent=2))
