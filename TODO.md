# Package

- [ ] Create the repository from `arras-energy/arras-module-template` and run `.github/new_module.py` (see `TEMPLATE.md`)
- [ ] Create the `approved` and `priority: *` labels and enable GitHub Pages (source: GitHub Actions)
- [ ] `DESIGN.md`: purpose and the module's decisions, agreed before the code
- [ ] Class validation against gridlabd's source (see `src/mymodule/_validate/`)
- [ ] `DATAMODEL.json` and `DATAMODEL.md` regenerated for the module's classes, with `REFERENCES` (and `GROUPS` if needed) in `.github/datamodel.py`
- [ ] First release (`YEAR.MONTH.0`)

# Module

- [ ] The classes and `mymodule::` globals of gridlabd's `module/mymodule`, replacing the example class `myclass`
- [ ] Every gridlabd autotest of `module/mymodule/autotest/` ported, or listed as not ported with the reason
