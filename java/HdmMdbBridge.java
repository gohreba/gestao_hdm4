import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.sql.*;
import java.util.*;

/** Ponte JDBC do aplicativo. Executa apenas SELECT SECTIONS e UPDATE parametrizado por PK. */
public class HdmMdbBridge {
    private static String quote(String identifier) {
        if (!identifier.matches("[A-Za-z_][A-Za-z_0-9]*")) {
            throw new IllegalArgumentException("Identificador SQL não permitido: " + identifier);
        }
        // UCanAccess aceita colchetes para nomes de tabelas/colunas do Access.
        // Aspas duplas podem ser tratadas como delimitadores de strings no dialeto Access.
        return "[" + identifier + "]";
    }
    private static String escaped(String text) {
        if (text == null) return "null";
        StringBuilder sb = new StringBuilder("\"");
        for (char ch : text.toCharArray()) {
            switch (ch) {
                case '\\': sb.append("\\\\"); break;
                case '"': sb.append("\\\""); break;
                case '\n': sb.append("\\n"); break;
                case '\r': sb.append("\\r"); break;
                case '\t': sb.append("\\t"); break;
                default: if (ch < 0x20) sb.append(String.format("\\u%04x", (int)ch)); else sb.append(ch);
            }
        }
        return sb.append('"').toString();
    }
    private static String scalar(Object item) {
        if (item == null) return "null";
        if (item instanceof Number || item instanceof Boolean) return item.toString();
        if (item instanceof byte[]) return escaped(Base64.getEncoder().encodeToString((byte[]) item));
        return escaped(item.toString());
    }
    private static String enc(String str) {
        return Base64.getUrlEncoder().withoutPadding().encodeToString(str.getBytes(StandardCharsets.UTF_8));
    }
    private static String dec(String str) {
        return new String(Base64.getUrlDecoder().decode(str), StandardCharsets.UTF_8);
    }
    private static String availableTables(Connection conn) {
        List<String> tableNames = new ArrayList<>();
        try (ResultSet catalog = conn.getMetaData().getTables(null, null, "%", new String[]{"TABLE"})) {
            while (catalog.next() && tableNames.size() < 80) {
                String name = catalog.getString("TABLE_NAME");
                if (name != null && !name.startsWith("MSys")) tableNames.add(name);
            }
            return tableNames.toString();
        } catch (SQLException ex) {
            return "(não foi possível obter metadados: " + ex.getMessage() + ")";
        }
    }
    /** Inventário somente-leitura de tabelas e colunas reais dos MDB exportados. */
    private static void tables(Connection conn) throws SQLException {
        StringBuilder sb=new StringBuilder();
        sb.append("{\"tables\":[");
        int n=0;
        try(ResultSet rs=conn.getMetaData().getTables(null,null,"%",new String[]{"TABLE"})) {
            while(rs.next()) {
                String name=rs.getString("TABLE_NAME");
                if(name==null || name.startsWith("MSys") || name.startsWith("~")) continue;
                if(n++>0) sb.append(',');
                sb.append("{\"table\":").append(escaped(name)).append(",\"columns\":[");
                int m=0;
                try(ResultSet cs=conn.getMetaData().getColumns(null,null,name,"%")) {
                    while(cs.next()) {
                        if(m++>0) sb.append(',');
                        sb.append("{\"name\":").append(escaped(cs.getString("COLUMN_NAME")));
                        sb.append(",\"type\":").append(escaped(cs.getString("TYPE_NAME")));
                        sb.append('}');
                    }
                }
                sb.append("]}");
            }
        }
        sb.append("],\"count\":").append(n).append('}');
        System.out.println(sb);
    }
    private static void snapshot(Connection conn, String table, int maxRecords) throws SQLException {
        String sql = "SELECT * FROM " + quote(table);
        try (Statement stmt=conn.createStatement(); ResultSet rs=stmt.executeQuery(sql)) {
            ResultSetMetaData meta = rs.getMetaData();
            int n = meta.getColumnCount();
            StringBuilder sb=new StringBuilder();
            sb.append("{\"table\":").append(escaped(table)).append(",\"columns\":[");
            for (int i=1; i<=n; i++) {
                if (i>1) sb.append(',');
                sb.append(escaped(meta.getColumnLabel(i)));
            }
            sb.append("],\"rows\":[");
            int count=0;
            boolean truncated=false;
            while (rs.next()) {
                if(count>=maxRecords) { truncated=true; break; }
                if (count++>0) sb.append(',');
                sb.append('{');
                for (int i=1; i<=n; i++) {
                    if(i>1) sb.append(',');
                    sb.append(escaped(meta.getColumnLabel(i))).append(':');
                    Object val=rs.getObject(i);
                    sb.append(scalar(val));
                }
                sb.append('}');
            }
            sb.append("],\"shown_rows\":").append(count).append(",\"truncated\":").append(truncated).append('}');
            System.out.println(sb.toString());
        } catch (SQLException ex) {
            throw new SQLException("Falha ao ler tabela " + table + " do MDB. "
                + "Tabelas disponíveis: " + availableTables(conn) + ". "
                + "Erro JDBC: " + ex.getMessage(), ex);
        }
    }
    private static void apply(Connection conn, String batchFile) throws Exception {
        List<String> lines=Files.readAllLines(Path.of(batchFile), StandardCharsets.UTF_8);
        int changed=0, skipped=0;
        conn.setAutoCommit(false);
        try {
            for (String line : lines) {
                if (line.isBlank()) continue;
                String[] bits=line.split("\\t", -1);
                if (bits.length != 6) throw new IllegalArgumentException("Registro de alteração inválido");
                String table=dec(bits[0]), keyColumn=dec(bits[1]), keyValue=dec(bits[2]), field=dec(bits[3]);
                double expected=Double.parseDouble(dec(bits[4])), requested=Double.parseDouble(dec(bits[5]));
                if (!Double.isFinite(expected) || !Double.isFinite(requested)) throw new IllegalArgumentException("Número inválido");
                String q="SELECT "+quote(field)+" FROM "+quote(table)+" WHERE "+quote(keyColumn)+" = ?";
                try (PreparedStatement stmt=conn.prepareStatement(q)) {
                    stmt.setString(1, keyValue);
                    try (ResultSet rs=stmt.executeQuery()) {
                        if (!rs.next()) throw new SQLException("Chave ausente em " + table+":"+keyValue);
                        double real=rs.getDouble(1);
                        if(rs.wasNull()) throw new SQLException("Campo de origem nulo em " + table+":"+field);
                        if(Math.abs(real-expected)>Math.max(1e-7,Math.abs(expected)*1e-8))
                            throw new SQLException("Conflito de concorrência em " + table + "." + field + " ("+expected+" != "+real+")");
                        if(rs.next()) throw new SQLException("Chave ambígua em " + table+":"+keyValue);
                    }
                }
                if (Math.abs(expected-requested)<=1e-9) { skipped++; continue; }
                String u="UPDATE "+quote(table)+" SET "+quote(field)+" = ? WHERE "+quote(keyColumn)+" = ?";
                try(PreparedStatement stmt=conn.prepareStatement(u)) {
                    stmt.setDouble(1, requested);
                    stmt.setString(2,keyValue);
                    int n=stmt.executeUpdate();
                    if(n!=1) throw new SQLException("Número inesperado de linhas alteradas: " + n);
                    changed++;
                }
            }
            conn.commit();
            System.out.println("{\"ok\":true,\"alterados\":"+changed+",\"sem_alteracao\":"+skipped+"}");
        } catch(Exception ex) {
            try {conn.rollback();} catch(Exception rollbackEx) {ex.addSuppressed(rollbackEx);}
            throw ex;
        }
    }
    private static void bindKey(PreparedStatement stmt, int i, String value) throws SQLException {
        if(value.startsWith("s:")) stmt.setString(i,value.substring(2));
        else if(value.startsWith("n:")) {
            double x=Double.parseDouble(value.substring(2));
            if(!Double.isFinite(x)) throw new IllegalArgumentException("Chave numérica inválida");
            stmt.setDouble(i,x);
        } else throw new IllegalArgumentException("Tipo de chave inválido");
    }
    private static void applyNetwork(Connection conn,String batchFile) throws Exception {
        List<String> lines=Files.readAllLines(Path.of(batchFile), StandardCharsets.UTF_8);
        if(lines.size()>50000) throw new IllegalArgumentException("Lote acima do limite");
        int changed=0;
        conn.setAutoCommit(false);
        try {
            for(String line:lines) {
                if(line.isBlank()) continue;
                String[] b=line.split("\\t",-1);
                if(b.length<6 || b.length%2!=0) throw new IllegalArgumentException("Lote inválido");
                for(int i=0;i<b.length;i++) b[i]=dec(b[i]);
                String table=b[0],field=b[1];
                String[] keys;
                if(table.equals("SECTIONS") && Set.of("MT_AADT","AADT_YEAR","ROUGHNESS").contains(field)) keys=new String[]{"SECT_ID"};
                else if(table.equals("TRAFFIC") && Set.of("AADT","YEAR").contains(field)) keys=new String[]{"SEC_ID","VEH_ID","VEH_CAT","YEAR_IDX"};
                else throw new IllegalArgumentException("Campo não autorizado: "+table+"."+field);
                if(b.length!=4+2*keys.length) throw new IllegalArgumentException("Chave incompleta");
                double old=Double.parseDouble(b[2]), next=Double.parseDouble(b[3]);
                if(!Double.isFinite(old)||!Double.isFinite(next)) throw new IllegalArgumentException("Número inválido");
                if(field.equals("ROUGHNESS") && (next<0.2||next>20) || Set.of("AADT","MT_AADT").contains(field) && (next<0||next>2000000||next!=Math.rint(next)) || Set.of("YEAR","AADT_YEAR").contains(field) && (next<1900||next>2199||next!=Math.rint(next))) throw new IllegalArgumentException("Valor fora da faixa: "+field);
                StringJoiner where=new StringJoiner(" AND ");
                for(int i=0;i<keys.length;i++) {
                    if(!keys[i].equals(b[4+i*2])) throw new IllegalArgumentException("Chave não autorizada");
                    where.add(quote(keys[i])+" = ?");
                }
                try(PreparedStatement q=conn.prepareStatement("SELECT "+quote(field)+" FROM "+quote(table)+" WHERE "+where)) {
                    for(int i=0;i<keys.length;i++) bindKey(q,i+1,b[5+i*2]);
                    try(ResultSet rs=q.executeQuery()) {
                        if(!rs.next()) throw new SQLException("Registro ausente: "+table+" "+Arrays.toString(b));
                        double real=rs.getDouble(1);
                        if(rs.wasNull()||Math.abs(real-old)>Math.max(1e-7,Math.abs(old)*1e-8)||rs.next()) throw new SQLException("Valor anterior divergente ou chave ambígua: "+table+"."+field);
                    }
                }
                try(PreparedStatement u=conn.prepareStatement("UPDATE "+quote(table)+" SET "+quote(field)+" = ? WHERE "+where)) {
                    u.setDouble(1,next);
                    for(int i=0;i<keys.length;i++) bindKey(u,i+2,b[5+i*2]);
                    if(u.executeUpdate()!=1) throw new SQLException("Número inesperado de registros alterados");
                }
                changed++;
            }
            conn.commit();
            System.out.println("{\"ok\":true,\"alterados\":"+changed+"}");
        } catch(Exception ex) {try {conn.rollback();} catch(Exception r){ex.addSuppressed(r);} throw ex;}
    }
    public static void main(String[] args) throws Exception {
        if(args.length<3) throw new IllegalArgumentException("Uso: snapshot MDB TABLE ou apply MDB BATCHFILE");
        Class.forName("net.ucanaccess.jdbc.UcanaccessDriver");
        String command=args[0];
        Path path=Path.of(args[1]).toAbsolutePath().normalize();
        if(!Files.exists(path) || !path.getFileName().toString().toLowerCase().endsWith(".mdb"))
            throw new IllegalArgumentException("Arquivo MDB não encontrado");
        try(Connection conn=DriverManager.getConnection("jdbc:ucanaccess://" + path)) {
            if("snapshot".equals(command)) snapshot(conn,args[2],200);
            else if("network_snapshot".equals(command) && Set.of("SECTIONS","TRAFFIC").contains(args[2])) snapshot(conn,args[2],10000);
            else if("network_apply".equals(command)) applyNetwork(conn,args[2]);
            else if("tables".equals(command)) tables(conn);
            else if("apply".equals(command)) apply(conn,args[2]);
            else throw new IllegalArgumentException("Comando inválido");
        }
    }
}
