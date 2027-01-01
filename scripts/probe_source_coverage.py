"""Check that a full redesign cannot silently omit source pages or its logo."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))
import provisioner


original_tenant_dir = provisioner.tenant_dir
original_wp = provisioner.wp
try:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        tenant = root / "tenant"
        agent = root / "agent"
        tenant.mkdir()
        agent.mkdir()
        provisioner.tenant_dir = lambda site_id: tenant
        provisioner.wp = lambda site_id, args, **kwargs: (
            "accueil\nservices\n" if args[:2] == ["post", "list"] else "reference_source")
        (tenant / "source-inventory.json").write_text(json.dumps({
            "pages": [{"url": "https://source.example/"}, {"url": "https://source.example/services/"}],
            "logo_candidates": ["https://source.example/logo.svg"], "truncated": False,
        }))
        assert provisioner.review_source_coverage("test", agent)["issues"]
        mapping = {"pages": [
            {"source_url": "https://source.example/", "target_slug": "accueil", "status": "included"},
            {"source_url": "https://source.example/services/", "target_slug": "services", "status": "included"},
        ], "logo": {"status": "included", "media_id": 123}}
        (agent / "source-map.json").write_text(json.dumps(mapping))
        assert provisioner.review_source_coverage("test", agent) == {"issues": [], "gaps": []}
        mapping["pages"][1]["target_slug"] = "absent"
        (agent / "source-map.json").write_text(json.dumps(mapping))
        assert provisioner.review_source_coverage("test", agent)["issues"]
        mapping["pages"][1] = {"source_url": "https://source.example/services/", "status": "unavailable", "reason": "Page privée"}
        (agent / "source-map.json").write_text(json.dumps(mapping))
        assert provisioner.review_source_coverage("test", agent)["gaps"]
        print("source_pages_and_logo_coverage", True)
finally:
    provisioner.tenant_dir = original_tenant_dir
    provisioner.wp = original_wp
