import { addLanguages } from "../strings.js";
import { NOTES, TROUBLE, VOICES, unpack } from "./keys.js";
import india from "./india.js";
import europe from "./europe.js";
import troubleIndia from "./trouble_india.js";
import troubleEurope from "./trouble_europe.js";
import notesIndia from "./notes_india.js";
import notesEurope from "./notes_europe.js";
import voicesIndia from "./voices_india.js";
import voicesEurope from "./voices_europe.js";

const tables = unpack({ ...india, ...europe });
for (const [packed, groups] of [[{ ...troubleIndia, ...troubleEurope }, TROUBLE], [{ ...notesIndia, ...notesEurope }, NOTES], [{ ...voicesIndia, ...voicesEurope }, VOICES]]) {
  for (const [code, words] of Object.entries(unpack(packed, groups))) Object.assign(tables[code], words);
}
addLanguages(tables);
