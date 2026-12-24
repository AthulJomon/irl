// Jest config for the app end-to-end tests. They render the app's real screens (from ../../app)
// and talk to a real irl. backend over HTTP. Run them with tests/app-integration/run.sh.
const path = require('path');

const appDir = path.resolve(__dirname, '../../app');

module.exports = {
  preset: 'jest-expo',
  rootDir: appDir,
  roots: [__dirname],
  setupFiles: [path.join(appDir, 'jest.setup.ts')],
  setupFilesAfterEnv: [path.join(__dirname, 'setup.ts')],
  moduleNameMapper: { '^@/(.*)$': path.join(appDir, 'src/$1') },
  moduleDirectories: ['node_modules', path.join(appDir, 'node_modules')],
  testTimeout: 90000,
  // The suites share one test database and reseed it, so they run one at a time.
  maxWorkers: 1,
};
