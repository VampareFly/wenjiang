// Render a local storyboard to a silent portrait MP4. Usage: node ... storyboard.json
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const {spawnSync} = require('node:child_process');
const {pathToFileURL} = require('node:url');
const {chromium} = require('../.agents/skills/guizang-social-card-skill/node_modules/playwright');

const fps = 24;
const encoder = process.env.FFMPEG || 'ffmpeg';
function encode(args) {
  const run = spawnSync(encoder, args, {encoding:'utf8'});
  if (run.error || run.status !== 0) throw Error(run.error?.message || run.stderr);
}
async function main() {
  const input = path.resolve(process.argv[2]);
  const dir = path.dirname(input);
  const board = JSON.parse(fs.readFileSync(input,'utf8'));
  if (!board.source || !board.scenes?.length) throw Error('请提供来源和分镜');
  encode(['-version']);
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(),'wenjiang-render-'));
  const browser = await chromium.launch({channel:'chrome', headless:true});
  const totalFrames = board.scenes.reduce((n,s) => n+Math.round(s.duration*fps),0);
  try {
    const page = await browser.newPage({viewport:{width:540,height:960},deviceScaleFactor:2});
    await page.goto(pathToFileURL(path.join(__dirname,'silent-video.html')).href);
    const timeline = [];
    let index = 0;
    for (const [i,scene] of board.scenes.entries()) {
      if (!['photo','diagram','note'].includes(scene.layout) || !Number.isFinite(scene.duration) || scene.duration < 1) throw Error('无效分镜 '+(i+1));
      const image = scene.image ? 'data:image/png;base64,'+fs.readFileSync(path.join(dir,scene.image)).toString('base64') : '';
      await page.evaluate(async ({series,scene,image}) => window.showScene(series,scene,image),{series:board.series,scene,image});
      const frames = Math.round(scene.duration*fps);
      for (let f=0;f<frames;) {
        const moving = scene.layout==='diagram' && scene.focus==='free' && f<fps;
        const hold = moving ? 1 : frames-f;
        await page.evaluate(t=>window.focusAt(t),moving ? f/(fps-1) : 1);
        const name = 'frame-'+index+'.png';
        index++;
        await page.screenshot({path:path.join(tmp,name)});
        if (i===0 && f===0) fs.copyFileSync(path.join(tmp,name),path.join(tmp,'poster.png'));
        timeline.push("file '"+name+"'","duration "+hold/fps);
        f+=hold;
      }
    }
    // The concat demuxer needs a final duplicate for the preceding hold duration.
    timeline.push("file 'frame-"+(index-1)+".png'");
    fs.writeFileSync(path.join(tmp,'list.txt'),timeline.join('\n')+'\n');
    const mp4=path.join(tmp,'sample.mp4');
    encode(['-v','error','-f','concat','-safe','1','-i',path.join(tmp,'list.txt'),'-vf','fps=24','-frames:v',String(totalFrames),'-an','-c:v','libx264','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',mp4]);
    encode(['-v','error','-xerror','-i',mp4,'-f','null','-']);
    for (const [from,to] of [['sample.mp4','无声图解.mp4'],['poster.png','视频封面.png']]) fs.copyFileSync(path.join(tmp,from),path.join(dir,to));
    console.log(board.scenes.length+' 个镜头，'+totalFrames/fps+' 秒；完整解码通过。');
  } finally {
    await browser.close();
    fs.rmSync(tmp,{recursive:true,force:true});
  }
}
main().catch(e=>{console.error(e.message);process.exitCode=1});
