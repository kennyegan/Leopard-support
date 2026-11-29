import {PageHeader} from '@/components/PageHeader';
import {SourceView} from '@/features/sources/SourceView';

export default async function Source({params, searchParams}: {params: Promise<{id: string}>, searchParams: Promise<{version?: string; section?: string}>}) {
 const {id} = await params;
 const query = await searchParams;
 return <><PageHeader/><main className="document" id="main">
  <SourceView id={id} version={typeof query.version === 'string' ? query.version : undefined} section={typeof query.section === 'string' ? query.section : undefined}/>
 </main></>;
}
