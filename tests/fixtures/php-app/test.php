<?php

require __DIR__.'/vendor/autoload.php';

$checks = [
    'locked dependency is installed' => interface_exists(Psr\Log\LoggerInterface::class),
    '.env has an application key' => str_contains((string) @file_get_contents(__DIR__.'/.env'), 'APP_KEY=base64:'),
    'frontend assets were built' => is_file(__DIR__.'/public/build/manifest.json'),
];

foreach ($checks as $name => $passed) {
    if (! $passed) {
        fwrite(STDERR, "failed: $name\n");
        exit(1);
    }
}
