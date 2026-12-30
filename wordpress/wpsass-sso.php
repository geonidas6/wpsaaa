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
