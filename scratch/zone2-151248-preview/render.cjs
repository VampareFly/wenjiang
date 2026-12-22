const {chromium}=require('../../.agents/skills/guizang-social-card-skill/node_modules/playwright');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const articleDir=path.resolve(__dirname,'../../articles/20261123-151248');
(async()=>{
  const browser=await chromium.launch({channel:'chrome',headless:true});
  try {
    const page=await browser.newPage({viewport:{width:390,height:844}});
    if(process.argv[2]==='wechat'){
      await page.goto(pathToFileURL(path.join(__dirname,'wechat-layout.html')).href);
      await page.locator('img').evaluateAll((imgs,base)=>imgs.forEach(i=>i.src=new URL(i.getAttribute('src'),base).href),pathToFileURL(articleDir+'/').href);
      await page.locator('img').evaluateAll(imgs=>Promise.all(imgs.map(i=>i.decode())));
      await page.screenshot({path:path.join(__dirname,'wechat-preview.png')});
      console.log(await page.evaluate(()=>({width:document.documentElement.scrollWidth,images:[...document.images].map(i=>i.naturalWidth)})));
      return;
    }
    await page.setViewportSize({width:1200,height:1500});
    await page.goto(pathToFileURL(path.join(__dirname,'cards.html')).href);
    await page.locator('.zone img').evaluateAll(imgs=>Promise.all(imgs.map(i=>i.decode())));
    const cards=page.locator('.poster');
    const metrics=[];
    for(let index=0;index<await cards.count();index++){
      const card=cards.nth(index);
      const file='小红书卡片-0'+(index+1)+'.png';
      const measurement=await card.evaluate(el=>{
        const rect=el.getBoundingClientRect(), children=[...el.querySelectorAll('.zone *')];
        const footer=el.querySelector('footer'), prior=footer.previousElementSibling;
        return {width:rect.width,height:rect.height,overflow:children.some(c=>{const r=c.getBoundingClientRect();return r.left<rect.left||r.right>rect.right+1||r.bottom>rect.bottom+1}),min_font_px:Math.min(...children.filter(c=>c.childNodes.length && [...c.childNodes].some(n=>n.nodeType===3&&n.textContent.trim())).map(c=>parseFloat(getComputedStyle(c).fontSize))),footer_gap_px:Math.floor(footer.getBoundingClientRect().top-prior.getBoundingClientRect().bottom),background_layer:getComputedStyle(el).backgroundImage!=='none'};
      });
      metrics.push({file,...measurement});
      await card.screenshot({path:path.join(__dirname,file)});
    }
    console.log(JSON.stringify(metrics));
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
