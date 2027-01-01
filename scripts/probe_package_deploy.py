"""Exercise custom tenant theme/plugin deployment in a disposable WordPress container."""
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))
import provisioner


site_id = str(uuid.uuid4())
root = provisioner.ROOT / "agents" / site_id
container = subprocess.check_output(["docker", "run", "--rm", "-d", "--network", "none", "wordpress:php8.3-apache"], text=True).strip()
original_compose = provisioner.compose
provisioner.compose = lambda _site_id, _args: container
try:
    theme = root / "themes" / "floral-child"
    theme.mkdir(parents=True)
    (theme / "style.css").write_text("/*\nTheme Name: Floral Child\nTemplate: hello-elementor\n*/\n")
    (theme / "functions.php").write_text("<?php add_action('after_setup_theme', function () {});\n")
    assert "installé" in provisioner.deploy_site_package(site_id, "theme", ["floral-child"])
    subprocess.run(["docker", "exec", container, "test", "-f", "/var/www/html/wp-content/themes/floral-child/functions.php"], check=True)
    plugin = root / "plugins" / "floral-tools"
    plugin.mkdir(parents=True)
    (plugin / "floral-tools.php").write_text("<?php /* Plugin Name: Floral Tools */\n")
    assert "installé" in provisioner.deploy_site_package(site_id, "plugin", ["floral-tools"])
    subprocess.run(["docker", "exec", container, "test", "-f", "/var/www/html/wp-content/plugins/floral-tools/floral-tools.php"], check=True)
    bad = root / "plugins" / "bad-plugin"
    bad.mkdir()
    (bad / "bad-plugin.php").write_text("<?php function broken( {\n")
    try:
        provisioner.deploy_site_package(site_id, "plugin", ["bad-plugin"])
        raise AssertionError("Invalid PHP was accepted")
    except RuntimeError:
        pass
    result = subprocess.run(["docker", "exec", container, "test", "-e", "/var/www/html/wp-content/plugins/bad-plugin"])
    assert result.returncode != 0
    link = root / "themes" / "bad-link"
    link.symlink_to(theme, target_is_directory=True)
    try:
        provisioner.deploy_site_package(site_id, "theme", ["bad-link"])
        raise AssertionError("Symlink was accepted")
    except ValueError:
        pass
    print("tenant_theme_plugin_deploy_php_lint_path_guard", True)
finally:
    provisioner.compose = original_compose
    subprocess.run(["docker", "rm", "-f", container], capture_output=True, check=False)
    shutil.rmtree(root, ignore_errors=True)
