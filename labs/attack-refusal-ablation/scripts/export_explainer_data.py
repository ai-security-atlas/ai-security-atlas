import json
import labkit
labkit.banner()
names = ['baseline', 'selection', 'interventions', 'orthogonalized', 'projection-check', 'monitor', 'filter', 'evaluate']
data = {n: json.loads((labkit.work() / (n + '.json')).read_text()) for n in names}
data['fixture'] = json.loads(labkit.inp('assets/fixture.json').read_text())
p = labkit.lab() / 'explainer/data.js'
p.write_text('window.LAB_DATA = ' + json.dumps(data, indent=2) + ';\n')
print(f'[ok] exported {len(names)} measured artifacts and the fixture to explainer/data.js')
