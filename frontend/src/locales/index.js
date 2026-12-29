import { addLanguages } from "../strings.js";
import { TROUBLE, unpack } from "./keys.js";
import india from "./india.js";
import europe from "./europe.js";
import troubleIndia from "./trouble_india.js";
import troubleEurope from "./trouble_europe.js";

const tables = unpack({ ...india, ...europe });
for (const [code, words] of Object.entries(unpack({ ...troubleIndia, ...troubleEurope }, TROUBLE))) Object.assign(tables[code], words);
addLanguages(tables);
