# Items to decide (2)

Read README.md first. Each item is shown as both readers saw it, with their two answers below.

---

## D1

- repository: `burggraf/property-manager`, file `README.md`
- the claim: **a file or folder exists at this path**: `data/schema.sql`
- introduced in commit `5d76a84da528` at line 144: [the file then](https://github.com/burggraf/property-manager/blob/5d76a84da5281c6daf090fa1f8c5e758c3a15db8/README.md?plain=1#L144)

```text
    139 | 
    140 | ## Utility Scripts
    141 | 
    142 | - `dev.sh`: run the local development server and open in browser
    143 | - `deploy-cloudflare.sh`: build and deploy to Cloudflare Pages
>>  144 | - `dump_schema.sh`: dump the database schema from Supabase to `./data/schema.sql`
    145 | - `fix_macos_app.sh`: to run a downloaded MacOS app version that's unsigned, run `fix_macos_app.sh <app-name>` such as `fix_macos_app.sh svelte5-template_macos.app`. This runs `xattr -cr svelte5-template_macos.app` to en
    146 | - `generate-types.sh`: generate typescript types from Supabase to `./src/lib/types/database.types.ts`
    147 | - `lock-up-keys.sh`: encrypt keys in `.keys.json` and write them to encrypted values in `.env`
    148 | - `make-icons.sh`: generate all app icons from the original icon svg in `./static/icon.svg`
    149 | - `setup-apps.sh`: initialize Capacitor apps for iOS and Android and create all app icons
```

- the commit in question: [`41f1e5dc5c97`](https://github.com/burggraf/property-manager/commit/41f1e5dc5c9705a69142db3001faef998353124f): 
- [the note after that commit](https://github.com/burggraf/property-manager/blob/41f1e5dc5c9705a69142db3001faef998353124f/README.md?plain=1) · [the repository after that commit](https://github.com/burggraf/property-manager/tree/41f1e5dc5c9705a69142db3001faef998353124f)
- what that commit did to the paths involved:
  - `D data/schema.sql`

Lookups in the file list after that commit (facts, not a judgement):
- entries equal to `data/schema.sql`: none
- entries ending in `/data/schema.sql`: none
- entries named `schema.sql` anywhere: none
- top-level entry `data`: present

**The two readings**

- Reading 1: `not_real`, `generated_or_local`; confidence low. Note: the file is what dump_schema.sh writes, and after the commit the script still writes to this place; that another line links to it as a file is a different claim
- Reading 2: `real`; confidence high. Note: none was written.

---

## D2

- repository: `LNPANDY/NX2Apple`, file `CONTRIBUTING.md`
- the claim: **a file or folder exists at this path**: `shader_map.tsv`
- introduced in commit `5dc76692ccfa` at line 30: [the file then](https://github.com/LNPANDY/NX2Apple/blob/5dc76692ccfa73f20efdde2dda6984bcd0d67687/CONTRIBUTING.md?plain=1#L30)

```text
     25 | 
     26 | - **Report a game that works** — if you got a title outside the verified list running, open an issue
     27 |   with the title ID, the update version, and what you did. It becomes a profile others can use.
     28 | - **Send the shaders that are missing** — if a game runs but stutters on first use of an effect, its
     29 |   shader variants are missing from the map. The host can dump what it cannot find
>>   30 |   (`DM_NVN_SHDUMP=<dir>`); attach those and we add them to `shader_map.tsv` for everyone.
     31 | 
     32 | Issues with a full `Documents/log.txt` get looked at first — that log usually names the exact
     33 | missing piece.
     34 | 
     35 | ## A pull request
```

- the commit in question: [`2bf5a206c2ef`](https://github.com/LNPANDY/NX2Apple/commit/2bf5a206c2efe746f307e362dcd3c92493ec2bfb): 
- [the note after that commit](https://github.com/LNPANDY/NX2Apple/blob/2bf5a206c2efe746f307e362dcd3c92493ec2bfb/CONTRIBUTING.md?plain=1) · [the repository after that commit](https://github.com/LNPANDY/NX2Apple/tree/2bf5a206c2efe746f307e362dcd3c92493ec2bfb)
- what that commit did to the paths involved:
  - `D dm/games/010012101468C000/shader_map.tsv`
  - `D dm/games/010012101468C000/shader_map.tsv`

Lookups in the file list after that commit (facts, not a judgement):
- entries equal to `shader_map.tsv`: none
- entries ending in `/shader_map.tsv`: none
- entries named `shader_map.tsv` anywhere: none

**The two readings**

- Reading 1: `real`; confidence low. Note: bare name for a file kept once per game; all copies left the repository with the engine, the sentence still says that it is added to here
- Reading 2: `not_real`, `not_about_this_repository`; confidence low. Note: The note says the engine (dm/ etc.) is not in this repository; shader_map.tsv belongs to the upstream engine built into engine/. The deleted copies under dm/games were leftover vendored files.

---
