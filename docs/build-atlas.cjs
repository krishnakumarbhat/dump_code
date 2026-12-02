// Build: node docs/build-atlas.cjs <directory containing node_modules> <new HTML path>
const fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const [deps,output]=process.argv.slice(2);if(!deps||!output)throw Error('Expected dependency directory and new output path');
const root=path.dirname(__dirname),modules=path.resolve(deps,'node_modules');const read=f=>fs.readFileSync(path.join(__dirname,f),'utf8');
const data=read('atlas-data.js');const git=(...args)=>execFileSync('git',args,{cwd:root,encoding:'utf8'}).trim();
const validate=new Function(data+`;return function(check){for(const [id,n] of Object.entries(nodes)){if(!zones[n[0]]||!n[6].length)throw Error(id);for(const p of n[6])check(p)}for(const layer of layers)if(!nodes[layer[2]])throw Error(layer);for(let scenario=0;scenario<scenarios.length;scenario++)for(let variant=0;variant<(variants[scenario]?.length||1);variant++){state={scenario,variant};for(const [a,b,t] of route())if(!nodes[a]||!nodes[b]||!t||a===b)throw Error([a,b,t])}};var state;`)();
const paths=new Set(git('ls-tree','-r','--name-only','HEAD','ALL_KPI').split(/\r?\n/));validate(p=>{if(!paths.has(p))throw Error('Untracked reference: '+p)});
const esbuild=require(path.join(modules,'esbuild'));if(esbuild.version!=='0.25.12'||require(path.join(modules,'three/package.json')).version!=='0.180.0')throw Error('Expected esbuild 0.25.12 and three 0.180.0');
const js=esbuild.buildSync({entryPoints:[path.join(__dirname,'atlas-scene.js')],nodePaths:[modules],bundle:true,format:'iife',platform:'browser',target:'es2022',write:false,minify:true}).outputFiles[0].text;
const license=fs.readFileSync(path.join(modules,'three/LICENSE'),'utf8');const html=read('atlas-template.html').replace('/* ATLAS_DATA */',()=>data).replace('/* ATLAS_REVISION */',()=>JSON.stringify(git('branch','--show-current')+' / '+git('rev-parse','--short','HEAD'))).replace('<!-- ATLAS_RENDERER -->',()=>`<!-- Three.js license:\n${license}\n-->\n<script>${js.replace(/<\/script/gi,'<\\/script')}</script>`);
fs.writeFileSync(output,html,{flag:'wx'});
