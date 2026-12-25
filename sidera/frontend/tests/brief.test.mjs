import {test} from 'node:test'
import assert from 'node:assert/strict'
import {brief} from '../src/brief.ts'

test('use the wire headline and prioritize concrete changes over background',()=>{
 const title='【市场对OpenAI偿债能力担忧加剧 贷款机构收紧融资条件】金十数据12月20日讯，据英国金融时报，贷款机构提高融资门槛，这使得该公司在为算力投资进行融资时变得更加困难'
 const source=title+'。据多名知情人士透露，OpenAI在寻求以芯片作为抵押获得融资时，尤其面临贷款机构提出的更高要求。以芯片作为抵押融资，正成为行业趋势。贷款条件趋严，包括缩短贷款期限，这凸显出一个趋势：投资者更谨慎。'
 const b=brief(title,source)
 assert.equal(b.heading,'市场对OpenAI偿债能力担忧加剧，贷款机构收紧融资条件')
 assert.equal(b.lines.length,3)
 assert.match(b.lines[1],/缩短贷款期限/)
 assert.equal(b.full,source)
 assert.ok(b.expand)
})
test('leave short news intact and do not duplicate the headline',()=>{
 assert.deepEqual(brief('公司尚未决定是否裁员','公司尚未决定是否裁员。').lines,[])
 assert.equal(brief('财联社12月20日电，公司计划增资','').heading,'公司计划增资')
})

test('expansion headlines retain the company, capex and planned multiple',()=>{
 const b=brief('AI光通信上游材料迎来大规模扩产','据DIGITIMES报道，日本JX先进金属（JX Advanced Metals）已批准1200亿日元（约7.41亿美元）的资本支出计划，拟将磷化铟（InP）衬底产能扩大至现有水平的十倍。磷化铟是光通信领域的关键半导体材料。')
 assert.equal(b.heading,'日本JX先进金属批准1200亿日元资本开支，拟将磷化铟衬底产能扩大至现有的十倍')
 assert.deepEqual(b.lines,['投资额折合约7.41亿美元'])
})
