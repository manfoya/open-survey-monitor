<?php
// Installe le CSWeb de test : base, dictionnaire d'exemple et comptes fictifs.
// Sans effet s'il est déjà installé.

const ADMIN = 'Admin-fictif-1';
const API = 'http://localhost/api';

function attendre_mysql(): PDO {
    for ($essai = 0; $essai < 90; $essai++) {
        try {
            return new PDO('mysql:host=csweb_db;dbname=csweb;charset=utf8mb4', 'root', 'racine-fictive',
                [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION]);
        } catch (PDOException) {
            sleep(2);
        }
    }
    exit("MySQL ne répond pas.\n");
}

function appeler(string $adresse, $corps, array $entetes = []): array {
    $requete = curl_init($adresse);
    curl_setopt_array($requete, [
        CURLOPT_POST => true, CURLOPT_POSTFIELDS => $corps, CURLOPT_HTTPHEADER => $entetes,
        CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT => 120,
    ]);
    $reponse = curl_exec($requete);
    return [curl_getinfo($requete, CURLINFO_HTTP_CODE), $reponse];
}

$pdo = attendre_mysql();

if (!file_exists('/var/www/html/src/config.php')) {
    [$code, $reponse] = appeler('http://localhost/setup/configure.php', http_build_query([
        'dbname' => 'csweb', 'dbhost' => 'csweb_db', 'dbusername' => 'root',
        'dbpassword' => 'racine-fictive', 'adminpassword' => ADMIN, 'timezone' => 'UTC',
        'filespath' => '/var/www/html/files', 'maxExecutionTime' => '300',
        'apiurl' => API . '/', 'upgrade' => '0',
    ]));
    if ($code !== 302) {
        exit("Installation refusée (HTTP $code).\n");
    }
}

[$code, $reponse] = appeler(API . '/token', json_encode([
    'client_id' => 'cspro_android', 'client_secret' => 'cspro', 'grant_type' => 'password',
    'username' => 'admin', 'password' => ADMIN,
]), ['Content-Type: application/json', 'Accept: application/json']);
$jeton = json_decode($reponse, true)['credentials']['access_token'] ?? exit("Pas de jeton (HTTP $code).\n");

[$code, $reponse] = appeler(API . '/dictionaries/', file_get_contents('/exemples/Household.dcf'),
    ['Authorization: Bearer ' . $jeton, 'Content-Type: text/plain']);
if ($code !== 200) {
    exit("Dictionnaire refusé (HTTP $code) : $reponse\n");
}

// Droits : 71 = lire les dictionnaires, 2 = lire les données.
$comptes = [
    ['lecteur', 'Lecture-fictive-1', 'Lecture seule', [71, 2]],
    ['sans_donnees', 'Sans-donnees-fictif-1', 'Sans données', [71]],
];
foreach ($comptes as [$nom, $mot, $role, $droits]) {
    $pdo->prepare('INSERT IGNORE INTO cspro_roles (name) VALUES (?)')->execute([$role]);
    $requete = $pdo->prepare('SELECT id FROM cspro_roles WHERE name = ?');
    $requete->execute([$role]);
    $id = $requete->fetchColumn();
    $pdo->prepare('DELETE FROM cspro_role_permissions WHERE role_id = ?')->execute([$id]);
    foreach ($droits as $droit) {
        $pdo->prepare('INSERT INTO cspro_role_permissions (role_id, permission_id) VALUES (?, ?)')
            ->execute([$id, $droit]);
    }
    $pdo->prepare('INSERT IGNORE INTO cspro_users (uuid, username, password, first_name, last_name, role) '
            . 'VALUES (UUID(), ?, ?, ?, ?, ?)')
        ->execute([$nom, password_hash($mot, PASSWORD_DEFAULT), 'Compte', 'Fictif', $id]);
}
echo "CSWeb de test prêt.\n";
