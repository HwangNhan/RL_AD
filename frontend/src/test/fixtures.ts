import type {RawRun} from '@/types/raw'
export function sampleRun():RawRun {
  return {id:'TEST',label:'Test fixture',fixture:true,metadata:{stage:'ToyGraph',warnings:['Collector warning'],quality:{limitations:['Limited collection'],disallowed_claims:['No exploit claim']}},
    graph_summary:{nodes:0},graph:{nodes:[{id:'virtual',name:'EXTERNAL_ATTACKER',type:'Virtual'},{id:'target',name:'TARGET',type:'User'}],edges:[]},
    path:{entry_node:'virtual',target_node:'target',entry_name:'EXTERNAL_ATTACKER',target_name:'TARGET',success:true,path_length:1,total_reward:100,goal_mode:'OBJECT_CONTROL',actions:[{id:'action-id',source:'virtual',target:'target',source_name:'Duplicate Name',target_name:'Duplicate Name',type:'ASREP_ROAST',capability:'dontreqpreauth'}]}}
}
