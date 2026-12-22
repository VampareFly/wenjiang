#!/usr/bin/env python3
"""
Build article.html for Topic 01 (超市10大伪健康食品避坑)
Strictly adheres to theme-graphite-minimal.md.
Wraps all text nodes cleanly in <span leaf="">.
Eliminates <figure>, <ul>, <li>.
"""

from pathlib import Path


def build_html() -> str:
    return """<section style="max-width:677px;margin:0 auto;background:#FFFFFF;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Hiragino Sans GB','Microsoft YaHei',sans-serif;color:#52525B;line-height:1.8;letter-spacing:0.3px;overflow-x:hidden;">

  <!-- 1. 开头导语卡片（纯白 + 上下细线，提取核心主线） -->
  <section style="margin:10px 10px 36px;padding:28px 22px 22px;border-top:1px solid #E4E4E7;border-bottom:1px solid #E4E4E7;background:#FFFFFF;">
    <p style="font-size:11px;color:#A1A1AA;letter-spacing:2px;margin:0 0 14px;font-weight:400;">
      <span leaf="">NOTE</span>
    </p>
    <p style="font-size:17px;font-weight:700;color:#27272A;margin:0;line-height:1.75;letter-spacing:0.4px;">
      <span leaf="">很多标榜低脂、高纤的精致食品，背后是用</span><span style="border-bottom:2px solid #1B4931;font-weight:700;color:#27272A;"><span leaf="">增稠剂、变性淀粉与果葡糖浆</span></span><span leaf="">重构出的工业假象；看懂配料表套路，才能把每天超60%的超加工热量置换回天然营养。</span>
    </p>
  </section>

  <!-- 2. 开篇引子 -->
  <section style="padding:0 10px 8px;">
    <p style="margin-bottom:22px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <span leaf="">不知道你逛超市时有没有过这样的体验：为了吃得健康自律，特意避开大鱼大肉，挑选包装上印着“0脂肪”、“全麦高纤”、“高钙高蛋白”、“纯天然植物基”的精致食品。</span>
    </p>
    <p style="margin-bottom:22px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <span leaf="">可买回家天天吃，肚子反而常常胀气鼓包，体重秤上的数字纹丝不动，甚至下午没过多久就心慌发馋、疯狂想找零食填补胃口。</span>
    </p>
    <p style="margin-bottom:22px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <span leaf="">很多时候，问题并不出在你的自律上。回看两代人之前的饮食，祖辈买来喝咖啡的是纯鲜奶油，吃的是全脂发酵酸奶，抹在面包上的是配料表只有鲜奶和盐的天然黄油；而今天我们推着购物车买回家的，往往是</span><strong style="color:#27272A;"><span leaf="">“为了迎合低脂概念而抽走天然油脂、再用化工增稠剂与果葡糖浆拼凑质感”的现代工程食品</span></strong><span leaf="">。</span>
    </p>
    <p style="margin-bottom:28px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <span leaf="">营养生理学与食品工业研究指出：现代人每天摄入的总热量中，超加工食品（Ultra-Processed Foods）的占比不知不觉已经超过了 60%。当工程调配出来的假口感成为代际习惯，我们的味蕾正在经历一场“温水煮青蛙”。把超市里最容易被误当成健康食品的 10 个典型品类拆解清楚，才能在结账前看穿配料表的隐藏套路。</span>
    </p>
  </section>

  <!-- 3. 本文脉络（极简三列导读） -->
  <section style="padding:0 10px 36px;">
    <p style="font-size:11px;color:#A1A1AA;margin:0 0 14px;letter-spacing:2px;">
      <span leaf="">本文脉络</span>
    </p>
    <section style="display:flex;justify-content:space-between;">
      <section style="flex:1;background:#FAFAFA;border-top:1px solid #E4E4E7;padding:16px 12px;margin-right:8px;">
        <p style="font-size:11px;color:#A1A1AA;font-weight:500;margin:0 0 6px;letter-spacing:1px;"><span leaf="">01</span></p>
        <p style="font-size:13px;font-weight:700;color:#27272A;margin:0;line-height:1.5;"><span leaf="">工业套路：货架工程逻辑</span></p>
      </section>
      <section style="flex:1;background:#FAFAFA;border-top:1px solid #E4E4E7;padding:16px 12px;margin-right:8px;">
        <p style="font-size:11px;color:#A1A1AA;font-weight:500;margin:0 0 6px;letter-spacing:1px;"><span leaf="">02</span></p>
        <p style="font-size:13px;font-weight:700;color:#27272A;margin:0;line-height:1.5;"><span leaf="">分类避坑：10大伪装食品</span></p>
      </section>
      <section style="flex:1;background:#FAFAFA;border-top:1px solid #E4E4E7;padding:16px 12px;">
        <p style="font-size:11px;color:#A1A1AA;font-weight:500;margin:0 0 6px;letter-spacing:1px;"><span leaf="">03</span></p>
        <p style="font-size:13px;font-weight:700;color:#27272A;margin:0;line-height:1.5;"><span leaf="">落地自救：90%全食物法则</span></p>
      </section>
    </section>
  </section>

  <!-- 分割线 -->
  <section style="padding:0 10px;">
    <section style="height:1px;background:#E4E4E7;margin:0;">
      <span leaf=""><br></span>
    </section>
  </section>

  <!-- 第一章节 -->
  <section style="padding:0 10px 14px;margin-top:28px;">
    <h3 style="font-size:18px;font-weight:700;color:#27272A;margin:0 0 14px;letter-spacing:0.3px;">
      <span style="border-bottom:2px solid #1B4931;padding-bottom:4px;"><span leaf="">一、为什么货架上的食品，越来越“像食物却不是食物”？</span></span>
    </h3>
    <p style="margin-bottom:22px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <span leaf="">要看懂加工食品的套路，首先要明白现代食品工程师的核心驱动力。</span>
    </p>
    <p style="margin-bottom:22px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <span leaf="">大自然生长出来的天然食材是有生命周期的：鲜奶会变酸，整切肉会氧化，新鲜油脂容易酸败，且每一批天然食材的风味都有微妙波动。为了让产品能在常温货架上存放几个月甚至一年而不变质，同时保证你在任何一家门店买到的口感都完全一模一样，现代工业采用了三步标准流水线：</span>
    </p>
    <p style="margin-bottom:18px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <strong style="color:#27272A;"><span leaf="">1. 抽走天然脂肪：</span></strong><span leaf="">脂肪是容易变质酸败的环节，打着“低脂轻负担”的名义把天然乳脂或动物油脂剔除；</span>
    </p>
    <p style="margin-bottom:18px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <strong style="color:#27272A;"><span leaf="">2. 化学重建口感：</span></strong><span leaf="">天然油脂被抽走后，食物会变得寡淡如水甚至味同嚼蜡，工程师便使用改性淀粉、大豆分离蛋白、食用胶（明胶/卡拉胶）与乳化剂，强行把质感“捏”回绵密厚实的假象；</span>
    </p>
    <p style="margin-bottom:24px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <strong style="color:#27272A;"><span leaf="">3. 超量糖盐香精遮味：</span></strong><span leaf="">加入大量高果葡糖浆、代糖、人工香精与呈味核苷酸二钠，直接刺激大脑多巴胺奖赏回路，让你产生“好吃又上瘾”的愉悦错觉。</span>
    </p>
    <p style="margin-bottom:26px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <span leaf="">这种流水线制造出来的产品成本极其低廉，货架期极长，但留给身体代谢系统的，却是一整套需要肝脏和肠道艰难解构的空能量与化学负担。</span>
    </p>

    <!-- 配图 1 -->
    <section style="border:1px solid #E4E4E7;padding:4px;margin:0 0 8px;">
      <section style="margin:0;overflow:hidden;">
        <span leaf=""><img src="配图1.png" alt="超市常见10大伪健康食品配料表隐蔽添加物与生化陷阱一览" style="max-width:100%;height:auto;display:block;margin:0 auto;"></span>
      </section>
    </section>
    <p style="font-size:12px;color:#A1A1AA;text-align:center;margin:0 0 26px;letter-spacing:0.5px;">
      <span leaf="">— 超市常见10大伪健康食品配料表隐蔽添加物与生化陷阱一览</span>
    </p>
  </section>

  <!-- 分割线 -->
  <section style="padding:0 10px;">
    <section style="height:1px;background:#E4E4E7;margin:0;">
      <span leaf=""><br></span>
    </section>
  </section>

  <!-- 第二章节 -->
  <section style="padding:0 10px 14px;margin-top:28px;">
    <h3 style="font-size:18px;font-weight:700;color:#27272A;margin:0 0 14px;letter-spacing:0.3px;">
      <span style="border-bottom:2px solid #1B4931;padding-bottom:4px;"><span leaf="">二、逐一排查：天天见怪不怪的 10 种伪装食品</span></span>
    </h3>
    <p style="margin-bottom:22px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <span leaf="">在日常购物中，以下 10 种食物最常被打上“方便、低脂、高蛋白”的健康光环，但翻开背面的配料表，往往藏着意想不到的成分：</span>
    </p>

    <p style="margin-bottom:18px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <strong style="color:#27272A;"><span leaf="">1. 咖啡伴侣（植脂末）：</span></strong><span leaf="">老一辈喝咖啡用的是天然鲜奶油，配料表只有一个“稀奶油”；而现代咖啡伴侣之所以被叫作“白浊增白剂（Whitener）”，是因为它本质上是用精炼植物油、葡萄糖浆、酪蛋白酸钠和乳化剂勾兑出来的白色乳浊液，没有一滴真正的奶，却全是高热量劣质油脂。</span>
    </p>

    <p style="margin-bottom:18px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <strong style="color:#27272A;"><span leaf="">2. 工业切片面包（伪全麦面包）：</span></strong><span leaf="">很多人吃传统手工慢发酵面包没有不适，但一吃超市包装切片面包就腹胀泛酸。工业面包为了在塑料袋里放两周依然松软不发霉，普遍添加了面团改良剂、防腐剂和抗结剂；更有不少所谓“全麦面包”，主料依然是精制白面粉，只是加入焦糖色素染成棕褐色，再撒几粒燕麦碎伪装全谷物。</span>
    </p>

    <p style="margin-bottom:18px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <strong style="color:#27272A;"><span leaf="">3. 风味果粒酸奶：</span></strong><span leaf="">很多标榜“低脂”、“益生菌”的果粒酸奶，翻开营养成分表往往令人吃惊——由于去除了醇厚的天然乳脂，厂家为了掩盖发酵的酸涩，加入了大量的果葡糖浆或白砂糖，外加果胶和变性淀粉增稠。同等体积下，一盒果粒风味酸奶的糖分甚至可能逼近碳酸饮料。</span>
    </p>

    <p style="margin-bottom:18px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <strong style="color:#27272A;"><span leaf="">4. 人造植物黄油（玛琪琳/植物奶油）：</span></strong><span leaf="">打着“零胆固醇、纯植物油打造”的旗号，其实是用大豆油、棕榈油等工业精炼植物油进行氢化或酯交换处理硬化而成的代用品。虽然许多产品标注“0 反式脂肪”，但根据食品标签规则，只要单份含量低于 0.5 克就可以法定标零，并不代表完全没有经过氢化改造。</span>
    </p>

    <p style="margin-bottom:18px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <strong style="color:#27272A;"><span leaf="">5. 再制干酪（塑料芝士片）：</span></strong><span leaf="">真正的天然干酪由新鲜牛奶加发酵菌、凝乳酶制成，经过数月自然陈化发酵；而很多早餐芝士片属于“再制干酪”，天然干酪含量可能仅占一半左右，其余全是水、乳清粉、植物油、磷酸盐交联剂与防腐剂融化重组而成的固体凝胶。</span>
    </p>

    <p style="margin-bottom:18px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <strong style="color:#27272A;"><span leaf="">6. 纯果汁与果汁饮料：</span></strong><span leaf="">即使标榜“100% 鲜榨无添加”，果汁在压榨过滤的过程中已经去掉了绝大部分宝贵的膳食纤维和植物细胞壁基质。喝下一大杯果汁，相当于把四五个水果里的游离果糖在几秒钟内一次性倾倒进消化道，绕过饱腹感中枢直接轰炸肝脏。</span>
    </p>

    <p style="margin-bottom:18px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <strong style="color:#27272A;"><span leaf="">7. 重组炸鸡块：</span></strong><span leaf="">鸡肉原本是优质的高蛋白来源，但工业预包装炸鸡块常常是由未经细分说明的禽肉边角料绞碎成肉泥，掺入 40%~60% 的大豆蛋白填料、黏合剂、磷酸盐保水剂，裹上面粉油炸后冷冻而成。真正的蛋白质被大幅稀释，吃进去的反而是浸透了反复煎炸植物油的面衣。</span>
    </p>

    <p style="margin-bottom:18px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <strong style="color:#27272A;"><span leaf="">8. 常温罐装奶酪粉：</span></strong><span leaf="">传统的意大利帕玛森干酪需要陈化 12 到 36 个月，水分极低；而货架上常温存放几年的塑料罐装奶酪粉，为了防止粉末在罐内结块变硬，常常添加了比例不低的微晶纤维素（一种从植物纤维提炼出的抗结增重填料）。</span>
    </p>

    <p style="margin-bottom:18px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <strong style="color:#27272A;"><span leaf="">9. 蟹柳（仿蟹肉棒）：</span></strong><span leaf="">虽然名字带“蟹”，甚至包装上印着诱人的深海雪蟹图案，但绝大部分蟹柳跟螃蟹毫无关系。它本质上是由低价冷水杂鱼肉糜（鱼糜）、变性淀粉、味精、红曲红色素以及增稠凝胶剂调味压制而成的仿制品，钠含量偏高且缺少真实海蟹的微量元素。</span>
    </p>

    <p style="margin-bottom:24px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <strong style="color:#27272A;"><span leaf="">10. 掺假勾兑蜂蜜：</span></strong><span leaf="">天然蜂蜜由蜜蜂采集花蜜酿造，富含天然酶类、多酚抗氧化物；但在全球抽检测试中，蜂蜜是极易被掺假的品类之一。部分劣质产品会使用廉价的高果糖玉米糖浆或大米糖浆掺杂稀释，不仅失去了天然蜂蜜的生物活性，更变成了纯粹的高升糖糖浆。</span>
    </p>

    <!-- 配图 2 -->
    <section style="border:1px solid #E4E4E7;padding:4px;margin:0 0 8px;">
      <section style="margin:0;overflow:hidden;">
        <span leaf=""><img src="配图2.png" alt="天然完整全食物与工程超加工食品在胃肠代谢与饱腹感上的差异对比" style="max-width:100%;height:auto;display:block;margin:0 auto;"></span>
      </section>
    </section>
    <p style="font-size:12px;color:#A1A1AA;text-align:center;margin:0 0 26px;letter-spacing:0.5px;">
      <span leaf="">— 天然完整全食物与工程超加工食品在胃肠代谢与饱腹感上的差异对比</span>
    </p>
  </section>

  <!-- 分割线 -->
  <section style="padding:0 10px;">
    <section style="height:1px;background:#E4E4E7;margin:0;">
      <span leaf=""><br></span>
    </section>
  </section>

  <!-- 第三章节 -->
  <section style="padding:0 10px 14px;margin-top:28px;">
    <h3 style="font-size:18px;font-weight:700;color:#27272A;margin:0 0 14px;letter-spacing:0.3px;">
      <span style="border-bottom:2px solid #1B4931;padding-bottom:4px;"><span leaf="">三、打破“温水煮青蛙”：在超市拿回真实食材掌控权</span></span>
    </h3>
    <p style="margin-bottom:22px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <span leaf="">营养生理学常借用“温水煮青蛙”来形容现代饮食的变迁：水温是一度一度悄悄升高的，青蛙察觉不到危险；现代加工食品也是一点一点替换原材料的，我们一代又一代人慢慢习惯了塑料般的标准化口感，甚至误把工业调配味当成了食物原本的味道。</span>
    </p>
    <p style="margin-bottom:22px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <span leaf="">要摆脱超加工食品的无意识绑架，并不需要因噎废食回归原始生活，而是要在日常采购中守住一条清晰的防线：</span>
    </p>

    <p style="margin-bottom:18px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <strong style="color:#27272A;"><span leaf="">1. 践行“90% 全食物法则”（The 90% Real Food Rule）：</span></strong><span leaf="">不必强求 100% 的绝对纯净，这在现代快节奏生活里很难长久执行。把目标定在日常饮食中</span><strong style="color:#27272A;"><span leaf=""> 90% 来源于自然界原本就长成那样的天然食物</span></strong><span leaf="">——看得出原型的整块肉类、新鲜蔬菜、根茎谷物、整颗坚果、全脂鲜奶与鸡蛋；剩下的 10% 留给生活社交与调味，压力会骤减，身体代谢也会逐渐恢复通畅。</span>
    </p>

    <p style="margin-bottom:18px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <strong style="color:#27272A;"><span leaf="">2. 看懂配料表的“前三位原则”：</span></strong><span leaf="">食品包装上的配料表是严格按照添加量由高到低依次排列的。如果一瓶号称健康的饮品或麦片，</span><strong style="color:#27272A;"><span leaf="">前三位赫然写着“水、白砂糖、果葡糖浆、植物油”</span></strong><span leaf="">，无论包装正面印着多少健康承诺，它本质上都是一罐糖油化合物；尽量选择配料表短小精悍的产品，真正的食物配料往往只有一两样，不需要一整页复杂的化学名词去修饰。</span>
    </p>

    <p style="margin-bottom:24px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <strong style="color:#27272A;"><span leaf="">3. 重新激活味蕾的天然敏感度：</span></strong><span leaf="">长期被超浓缩的糖盐香精轰炸后，我们的舌头对天然食材会失去感知能力，觉得寡淡无味。尝试在厨房里多使用迷迭香、黑胡椒、孜然、天然生姜、大蒜、天然酿造酱油等天然香料烹饪，让大脑多巴胺中枢逐步脱敏，重新品尝出真实食材自身的天然鲜美。</span>
    </p>

    <!-- 配图 3 -->
    <section style="border:1px solid #E4E4E7;padding:4px;margin:0 0 8px;">
      <section style="margin:0;overflow:hidden;">
        <span leaf=""><img src="配图3.png" alt="摆脱超加工食品温水煮青蛙陷阱的90%全食物天然饮食落地框架" style="max-width:100%;height:auto;display:block;margin:0 auto;"></span>
      </section>
    </section>
    <p style="font-size:12px;color:#A1A1AA;text-align:center;margin:0 0 26px;letter-spacing:0.5px;">
      <span leaf="">— 摆脱超加工食品温水煮青蛙陷阱的90%全食物天然饮食落地框架</span>
    </p>

    <!-- 安全底线提醒 -->
    <section style="border-left:3px solid #1B4931;padding:14px 0 14px 20px;margin:0 0 26px;background:#FAFAFA;">
      <p style="font-size:14px;color:#27272A;margin:0 0 10px;line-height:1.8;font-weight:700;">
        <span leaf="">健康底线与安全边界提示：</span>
      </p>
      <p style="font-size:14px;color:#3F3F46;margin:0 0 10px;line-height:1.8;text-align:justify;">
        <strong style="color:#27272A;"><span leaf="">1. 不过度制造食物焦虑：</span></strong>
        <span leaf="">超加工食品是工业文明的产物，偶尔聚餐或应急食用并不会对身体造成永久性伤害；真正决定长期健康的是日常 80%~90% 的基础饮食基底，不要因此对正常进食产生恐慌或心理负担；</span>
      </p>
      <p style="font-size:14px;color:#3F3F46;margin:0;line-height:1.8;text-align:justify;">
        <strong style="color:#27272A;"><span leaf="">2. 特殊人群的个体化权衡：</span></strong>
        <span leaf="">正在严格遵医嘱控制血脂、尿酸或有乳糖不耐受的特殊人群，在调整全脂乳制品、肉类或高纤维食材时，需结合自身生化体检指标与临床医师建议分步过渡，不盲目极端切入。</span>
      </p>
    </section>

    <p style="margin-bottom:32px;font-size:15px;line-height:1.8;text-align:justify;color:#52525B;letter-spacing:0.3px;">
      <span leaf="">逛超市时多花两秒钟翻到背面看看配料表，看懂那些被科技包装出来的“伪健康套路”——吃真正的食物，身体才会有踏实而轻松的充沛精力。</span>
    </p>
  </section>

  <!-- END 分割线 -->
  <section style="padding:0 10px 32px;">
    <section style="text-align:center;margin:0;">
      <section style="display:flex;align-items:center;justify-content:center;">
        <span style="height:1px;width:48px;background:#E4E4E7;margin-right:16px;"><span leaf=""><br></span></span>
        <span style="font-size:10px;color:#A1A1AA;letter-spacing:4px;font-weight:500;"><span leaf="">END</span></span>
        <span style="height:1px;width:48px;background:#E4E4E7;margin-left:16px;"><span leaf=""><br></span></span>
      </section>
    </section>
  </section>

</section>
"""


def main():
    html_content = build_html()
    target = Path("articles/20261117-141255/article.html")
    target.write_text(html_content, encoding="utf-8")
    print(f"Written {target}, length: {len(html_content)}")


if __name__ == "__main__":
    main()
