import unittest
from plan import requires_container

class TestPlan(unittest.TestCase):
    def test_policy(self):
        patterns=[r'frontend/src/.*\.tsx',r'README\.md']
        for changes,expected in [([('M','frontend/src/App.tsx')],False),([('M','README.md')],False),([('A','frontend/src/App.tsx')],True),([('M','Dockerfile')],True),([('M','frontend/src/config/App.tsx')],True),([('M','frontend/src/App.tsx'),('M','frontend/package-lock.json')],True),([],True)]:
            with self.subTest(changes=changes): self.assertEqual(requires_container(changes,patterns),expected)
        broad=[r'.*']
        for name in ('bun.lock','bun.lockb','pnpm-lock.yaml','yarn.lock','.yarnrc.yml','backend/go.sum','backend/go.mod','api/build.gradle.kts','composer.lock','uv.lock','requirements-dev.txt','app/pubspec.lock','src/App.csproj','Directory.Packages.props','frontend/package-lock.json'):
            with self.subTest(dependency_file=name): self.assertTrue(requires_container([('M',name)],broad))
        self.assertFalse(requires_container([('M','frontend/src/lock.ts')],broad))
        self.assertTrue(requires_container([('M','README.md')],patterns,True))
        self.assertTrue(requires_container([('M','README.md')],[]))
if __name__=='__main__': unittest.main()