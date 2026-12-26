<?php
// Deja Dolibarr listo para el circuito: pesos como moneda propia, dólares y euros, y un usuario para
// n8n que no puede entrar a la página. Corre en cada arranque y se puede repetir.
require_once '/var/www/html/master.inc.php';
require_once DOL_DOCUMENT_ROOT.'/core/lib/admin.lib.php';
require_once DOL_DOCUMENT_ROOT.'/user/class/user.class.php';
require_once DOL_DOCUMENT_ROOT.'/multicurrency/class/multicurrency.class.php';

function must($ok, $what)
{
    if (!$ok) {
        fwrite(STDERR, "No pude: $what\n");
        exit(1);
    }
}

$user->fetch(0, 'admin');
must($user->id > 0, 'encontrar al administrador');
dolibarr_set_const($db, 'MAIN_MONNAIE', 'ARS', 'chaine', 0, '', $conf->entity);
$conf->currency = 'ARS';

// Una moneda que no esté acá la guardaría como pesos, sin avisar. La cotización es de ejemplo: lo que se
// compara al cargar es el total en la moneda de la factura.
foreach (array('USD' => 1450.0, 'EUR' => 1700.0) as $code => $pesos) {
    if (!MultiCurrency::getIdFromCode($db, $code)) {
        $new = new MultiCurrency($db);
        $new->code = $code;
        $new->name = $code;
        $new->create($user);
    }
    $currency = new MultiCurrency($db);  // hay que buscarla de nuevo: recién creada no trae su número
    $currency->fetch(0, $code);
    must($currency->id > 0, "agregar la moneda $code");
    if (empty($currency->rate->rate)) {
        must($currency->addRate(1 / $pesos), "ponerle cotización a $code");
    }
}

$robot = new User($db);
if ($robot->fetch(0, 'n8n') <= 0) {
    $robot->login = 'n8n';
    $robot->lastname = 'n8n';
    must($robot->create($user) > 0, 'crear el usuario de n8n');
}
$robot->api_key = getenv('ERP_API_KEY');
must($robot->update($user, 1) >= 0, 'guardar la clave de n8n');
// Ver y crear terceros; ver proveedores; ver y crear facturas de proveedor. Con estos permisos Dolibarr
// igual lo deja confirmar y pagar: eso lo cierra only-drafts.conf.
foreach (array(121, 122, 1181, 1231, 1232) as $right) {
    must($robot->addrights($right) > 0, "dar el permiso $right");
}
print "Dolibarr listo para el circuito.\n";
