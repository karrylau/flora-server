<?php  // Moodle configuration file for local FLoRA deployment

unset($CFG);
global $CFG;
$CFG = new stdClass();

$CFG->dbtype    = 'mysqli';
$CFG->dblibrary = 'native';
$CFG->dbhost    = getenv('MYSQL_HOST') ?: 'mysql';
$CFG->dbname    = 'moodle';
$CFG->dbuser    = getenv('MYSQL_USER') ?: 'root';
$CFG->dbpass    = getenv('MYSQL_ROOT_PASSWORD') ?: 'change_me_db_pass';
$CFG->prefix    = 'mdl_';
$CFG->dboptions = array (
  'dbpersist' => 0,
  'dbport' => (int)(getenv('MYSQL_PORT') ?: 3306),
  'dbsocket' => '',
  'dbcollation' => 'utf8mb4_unicode_ci',
);

$raw_host = !empty($_SERVER['HTTP_X_FORWARDED_HOST'])
    ? $_SERVER['HTTP_X_FORWARDED_HOST']
    : (!empty($_SERVER['HTTP_HOST']) ? $_SERVER['HTTP_HOST'] : '');
$primary_host = strtolower(trim(explode(',', $raw_host)[0]));
$public_host = strtolower(trim(getenv('PUBLIC_HOST') ?: ''));
$public_scheme = strtolower(trim(getenv('PUBLIC_SCHEME') ?: 'https'));

if ($public_host !== '' && ($primary_host === $public_host || strpos($primary_host, $public_host . ':') === 0)) {
    $CFG->wwwroot       = $public_scheme . '://' . $public_host . '/moodle';
    $CFG->sslproxy      = ($public_scheme === 'https');
    $CFG->localcachedir = '/var/www/moodledata/localcache_public';
} else {
    $CFG->wwwroot       = getenv('MOODLE_WWWROOT') ?: 'http://localhost:18081/moodle';
}
$CFG->dataroot  = '/var/www/moodledata';
$CFG->admin     = 'admin';

$CFG->directorypermissions = 0777;

require_once(__DIR__ . '/lib/setup.php');
