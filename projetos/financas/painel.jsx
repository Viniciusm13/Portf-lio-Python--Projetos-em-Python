import React, {useState} from "react";
import {createRoot} from "react-dom/client";
import {HistoricoGastos, RegistroGasto, useOperacao} from "./Gastos.jsx";

function App() {
    const operacao = useOperacao("teste");
    const [aberto, abrir] = useState(false);
    return <main><h1>Carteira demonstrativa</h1>
        <HistoricoGastos operacao={operacao} registrar={()=>abrir(true)}/>
        <RegistroGasto aberto={aberto} fechar={()=>abrir(false)} ambiente="teste"
            operacao={operacao} aoHistorico={()=>abrir(false)}/>
    </main>;
}
createRoot(document.querySelector("#app")).render(<App/>);
