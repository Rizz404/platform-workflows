import 'package:path/path.dart' as p;

/// The KEY=VALUE pairs of a .env file.
Map<String, String> parseEnv(String text) => {
  for (final line in text.split('\n'))
    if (line.contains('='))
      line.substring(0, line.indexOf('=')): line.substring(
        line.indexOf('=') + 1,
      ),
};

String libraryPath(String name) => p.posix.join('lib', name);
