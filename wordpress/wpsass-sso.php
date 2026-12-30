<?php
/**
 * Plugin Name: Wpsass Site Access
 * Description: Short-lived owner login from the Wpsass dashboard.
 */
add_action('init', static function () {
    if (!isset($_GET['wpsass_sso']) || !is_string($_GET['wpsass_sso'])) {
        return;
    }
    $ticket = $_GET['wpsass_sso'];
    if (strlen($ticket) > 1024 || !preg_match('/^([A-Za-z0-9_-]+)\.([a-f0-9]{64})$/', $ticket, $parts)) {
        status_header(403);
        exit;
    }
    $secret = getenv('WPSASS_SSO_SECRET');
    $site_id = getenv('WPSASS_SITE_ID');
    if (!$secret || !$site_id || !hash_equals(hash_hmac('sha256', $parts[1], $secret), $parts[2])) {
        status_header(403);
        exit;
    }
    $payload = base64_decode(strtr($parts[1], '-_', '+/'), true);
    $data = $payload ? json_decode($payload, true) : null;
    if (!is_array($data) || ($data['site'] ?? '') !== $site_id || !isset($data['exp'], $data['nonce'])
        || !is_int($data['exp']) || $data['exp'] < time() || $data['exp'] > time() + 90
        || !is_string($data['nonce']) || !preg_match('/^[A-Za-z0-9_-]{10,40}$/', $data['nonce'])) {
        status_header(403);
        exit;
    }
    $nonce_key = 'wpsass_sso_' . $data['nonce'];
    if (get_transient($nonce_key)) {
        status_header(403);
        exit;
    }
    set_transient($nonce_key, 1, 120);
    $owner = get_user_by('login', 'siteowner');
    if (!$owner || !user_can($owner, 'manage_options')) {
        status_header(403);
        exit;
    }
    wp_set_current_user($owner->ID);
    wp_set_auth_cookie($owner->ID, false, is_ssl());
    header('Referrer-Policy: no-referrer');
    nocache_headers();
    wp_safe_redirect(admin_url());
    exit;
});

/** Preview tickets use a key separate from owner-login tickets. */
function wpsass_preview_data($ticket, $type) {
    $site_id = getenv('WPSASS_SITE_ID');
    $secret = getenv('WPSASS_SSO_SECRET');
    if (!$site_id || !$secret || !is_string($ticket) || strlen($ticket) > 1024
        || !preg_match('/^([A-Za-z0-9_-]+)\.([a-f0-9]{64})$/', $ticket, $parts)) {
        return false;
    }
    $preview_key = hash_hmac('sha256', 'preview', $secret);
    if (!hash_equals(hash_hmac('sha256', $parts[1], $preview_key), $parts[2])) {
        return false;
    }
    $payload = base64_decode(strtr($parts[1], '-_', '+/'), true);
    $data = $payload ? json_decode($payload, true) : null;
    return is_array($data) && ($data['type'] ?? '') === $type && ($data['site'] ?? '') === $site_id
        && isset($data['exp']) && is_int($data['exp']) && $data['exp'] >= time()
        && $data['exp'] <= time() + ($type === 'preview_ticket' ? 90 : 3700) ? $data : false;
}

function wpsass_preview_allowed() {
    if (get_option('wpsass_published') === '1' || is_user_logged_in()) {
        return true;
    }
    return isset($_COOKIE['wpsass_preview']) && wpsass_preview_data($_COOKIE['wpsass_preview'], 'preview_session');
}

add_action('init', static function () {
    if (!isset($_GET['wpsass_preview_auth'])) {
        return;
    }
    status_header(wpsass_preview_allowed() ? 204 : 403);
    exit;
}, 20);

add_action('template_redirect', static function () {
    if (wpsass_preview_allowed()) {
        return;
    }
    $ticket = $_GET['wpsass_preview'] ?? null;
    $data = wpsass_preview_data($ticket, 'preview_ticket');
    if ($data && isset($data['nonce']) && is_string($data['nonce'])
        && preg_match('/^[A-Za-z0-9_-]{10,40}$/', $data['nonce'])
        && !get_transient('wpsass_preview_' . $data['nonce'])) {
        set_transient('wpsass_preview_' . $data['nonce'], 1, 120);
        $expires = time() + 3600;
        $payload = rtrim(strtr(base64_encode(wp_json_encode([
            'type' => 'preview_session', 'site' => getenv('WPSASS_SITE_ID'), 'exp' => $expires,
        ])), '+/', '-_'), '=');
        $key = hash_hmac('sha256', 'preview', getenv('WPSASS_SSO_SECRET'));
        $cookie = $payload . '.' . hash_hmac('sha256', $payload, $key);
        setcookie('wpsass_preview', $cookie, [
            'expires' => $expires, 'path' => '/', 'secure' => true, 'httponly' => true, 'samesite' => 'Lax',
        ]);
        header('Referrer-Policy: no-referrer');
        nocache_headers();
        wp_safe_redirect(remove_query_arg('wpsass_preview'));
        exit;
    }
    nocache_headers();
    status_header(403);
    header('Content-Type: text/html; charset=utf-8');
    echo '<!doctype html><html lang="fr"><meta charset="utf-8"><title>Aperçu privé</title><body><h1>Ce site est en cours de création.</h1><p>Son propriétaire peut le voir depuis Wpsass.</p></body></html>';
    exit;
});

add_filter('rest_authentication_errors', static function ($result) {
    if ($result || wpsass_preview_allowed()) {
        return $result;
    }
    return new WP_Error('wpsass_private', 'Ce site est en cours de création.', ['status' => 403]);
});

add_action('wp_enqueue_scripts', static function () {
    wp_enqueue_script('wpsass-preview-select', content_url('/mu-plugins/wpsass-preview-select.js'), [], '1.0.2', true);
});
