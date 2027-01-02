import 'dart:io';

import 'package:flutter_fixture/config.dart';
import 'package:flutter_test/flutter_test.dart';

// CI writes .env and lib/libobjectbox.so from the ci-flutter.yaml inputs.
final _ci = Platform.environment['CI'] == 'true';

void main() {
  test('parses KEY=VALUE lines', () {
    expect(parseEnv('A=1\nnoise\nB=x=y\n'), {'A': '1', 'B': 'x=y'});
  });

  test(
    'ci-flutter.yaml provides the synthetic .env and the native library',
    () {
      if (!_ci) return;
      expect(parseEnv(File('.env').readAsStringSync()), {
        'GREETING': 'synthetic',
      });
      expect(File(libraryPath('libobjectbox.so')).existsSync(), isTrue);
    },
  );
}
